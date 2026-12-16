"""DRF serializers for Wait Ko Bolo NO (WKBN) API."""

import math
import os
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from .models import (
    CustomerNotificationPreference,
    InAppNotification,
    NotificationEvent,
    Organization,
    OrganizationNotificationSettings,
    Queue,
    QueueToken,
    ServiceCounter,
    StaffMember,
    TokenHistory,
    UserProfile,
)
from .notifications import (
    mask_email,
    mask_phone_number,
    normalize_phone_e164,
    notification_service,
)
from .uploads import validate_uploaded_logo_file

User = get_user_model()

PHONE_PATTERN = re.compile(r'^[0-9+\-\s()]{7,20}$')
ALLOWED_LOGO_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg'}
MAX_LOGO_BYTES = 2 * 1024 * 1024


def build_public_app_url(path: str) -> str:
    """Build full public frontend URL when FRONTEND_PUBLIC_URL is configured."""
    base = getattr(settings, 'FRONTEND_PUBLIC_URL', '').strip().rstrip('/')
    if not base:
        return path
    return f'{base}{path}'


def compute_queue_availability(queue: Queue) -> str:
    """Return customer-facing queue availability: OPEN, PAUSED, CLOSED, or FULL."""
    if queue.organization and (
        not queue.organization.is_active
        or not queue.organization.accepting_walkins
    ):
        return 'CLOSED'
    if not queue.is_active or queue.status == Queue.Status.CLOSED:
        return 'CLOSED'
    if queue.status == Queue.Status.PAUSED:
        return 'PAUSED'
    if queue.max_capacity is not None:
        waiting_count = (
            queue.annotated_waiting_count
            if hasattr(queue, 'annotated_waiting_count')
            else queue.tokens.filter(status=QueueToken.Status.WAITING).count()
        )
        if waiting_count >= queue.max_capacity:
            return 'FULL'
    return 'OPEN'


def get_effective_active_counters(queue: Queue) -> int:
    """Return active counter capacity serving the given queue."""
    if queue.counter_id is not None:
        return 1
    if queue.organization_id is not None:
        if hasattr(queue, 'annotated_org_active_counters_count'):
            return max(1, int(queue.annotated_org_active_counters_count or 0))
        active_count = queue.organization.counters.filter(is_active=True).count()
        return max(1, active_count)
    return 1


def compute_token_tracking(token: QueueToken) -> dict:
    """Compute live position ahead and approximate estimated wait time for a token."""
    queue = token.queue
    serving_tokens = queue.tokens.filter(
        status=QueueToken.Status.SERVING
    ).order_by('-served_at', '-token_number')
    serving_token = serving_tokens.first()
    serving_count = serving_tokens.count()
    active_counters = get_effective_active_counters(queue)

    if token.status == QueueToken.Status.WAITING:
        ahead_count = queue.tokens.filter(
            status=QueueToken.Status.WAITING,
            token_number__lt=token.token_number,
        ).count()
        position_ahead = ahead_count + serving_count
        estimated_wait_minutes = (
            math.ceil((position_ahead * queue.avg_service_minutes) / active_counters)
            if position_ahead > 0
            else 0
        )
    else:
        position_ahead = 0
        estimated_wait_minutes = 0

    return {
        'position_ahead': position_ahead,
        'estimated_wait_minutes': estimated_wait_minutes,
        'active_counters_count': active_counters,
        'currently_serving_code': serving_token.token_code if serving_token else None,
        'is_estimate_approximate': True,
        'estimate_note': 'Approximate wait time based on queue pace and active counters.',
    }


def resolve_org_logo_url(organization: Organization | None, request=None) -> str:
    """Resolve an organization's display logo URL safely."""
    if not organization:
        return ''
    if organization.logo_file:
        url = organization.logo_file.url
        return request.build_absolute_uri(url) if request else url
    return organization.logo or ''


class OrganizationSerializer(serializers.ModelSerializer):
    """Serializer for business/service organizations and onboarding profiles."""

    owner_id = serializers.IntegerField(read_only=True)
    queue_count = serializers.SerializerMethodField()
    waiting_count = serializers.SerializerMethodField()
    counter_count = serializers.SerializerMethodField()
    logo_display_url = serializers.SerializerMethodField()
    access_role = serializers.SerializerMethodField()
    assigned_counter_ids = serializers.SerializerMethodField()
    public_display_path = serializers.SerializerMethodField()
    public_display_url = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = [
            'id',
            'owner_id',
            'access_role',
            'assigned_counter_ids',
            'name',
            'slug',
            'public_display_path',
            'public_display_url',
            'category',
            'description',
            'email',
            'phone',
            'address',
            'logo',
            'logo_file',
            'logo_display_url',
            'is_active',
            'accepting_walkins',
            'default_avg_service_minutes',
            'queue_count',
            'waiting_count',
            'counter_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'owner_id',
            'access_role',
            'assigned_counter_ids',
            'slug',
            'public_display_path',
            'public_display_url',
            'logo_display_url',
            'queue_count',
            'waiting_count',
            'counter_count',
            'created_at',
            'updated_at',
        ]

    def to_internal_value(self, data):
        if hasattr(data, 'getlist'):
            mutable = data.copy()
            for bool_field in ('is_active', 'accepting_walkins'):
                if bool_field not in mutable:
                    if self.partial and self.instance is not None:
                        mutable[bool_field] = (
                            'true'
                            if getattr(self.instance, bool_field)
                            else 'false'
                        )
                    elif not self.partial:
                        mutable[bool_field] = 'true'
            data = mutable
        return super().to_internal_value(data)

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError(
                'Business name must be at least 2 characters long.'
            )
        return cleaned

    def validate_category(self, value: str) -> str:
        cleaned = value.strip()
        return cleaned or 'General Service'

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_phone(self, value: str) -> str:
        cleaned = value.strip()
        if cleaned and not PHONE_PATTERN.match(cleaned):
            raise serializers.ValidationError(
                'Enter a valid phone number (7–20 digits, spaces, +, -, or parentheses).'
            )
        return cleaned

    def validate_default_avg_service_minutes(self, value: int) -> int:
        if value < 1 or value > 240:
            raise serializers.ValidationError(
                'Default service duration must be between 1 and 240 minutes.'
            )
        return value

    def validate_logo(self, value: str) -> str:
        cleaned = (value or '').strip()
        if cleaned and not cleaned.lower().startswith(('http://', 'https://')):
            raise serializers.ValidationError(
                'Logo URL must use http:// or https://.'
            )
        return cleaned

    def validate_logo_file(self, value):
        return validate_uploaded_logo_file(value)

    def _find_prefetched_staff(self, obj: Organization, user):
        cache = getattr(obj, '_prefetched_objects_cache', {})
        if 'staff_members' in cache:
            for member in cache['staff_members']:
                if member.user_id == user.id and member.is_active:
                    return member
            return None
        return obj.staff_members.filter(user=user, is_active=True).first()

    def get_access_role(self, obj: Organization) -> str:
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated:
            return 'NONE'
        if obj.owner_id == user.id:
            return 'OWNER'
        staff = self._find_prefetched_staff(obj, user)
        return staff.role if staff else 'NONE'

    def get_assigned_counter_ids(self, obj: Organization) -> list[int]:
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated or obj.owner_id == user.id:
            return []
        staff = self._find_prefetched_staff(obj, user)
        if not staff:
            return []
        return [c.id for c in staff.counters.all()]

    def get_logo_display_url(self, obj: Organization) -> str:
        return resolve_org_logo_url(obj, request=self.context.get('request'))

    def get_public_display_path(self, obj: Organization) -> str:
        return f'/display/{obj.slug}'

    def get_public_display_url(self, obj: Organization) -> str:
        return build_public_app_url(self.get_public_display_path(obj))

    def get_queue_count(self, obj: Organization) -> int:
        if hasattr(obj, 'annotated_queue_count'):
            return int(obj.annotated_queue_count or 0)
        return obj.queues.count()

    def get_waiting_count(self, obj: Organization) -> int:
        if hasattr(obj, 'annotated_waiting_count'):
            return int(obj.annotated_waiting_count or 0)
        return QueueToken.objects.filter(
            queue__organization=obj,
            status=QueueToken.Status.WAITING,
        ).count()

    def get_counter_count(self, obj: Organization) -> int:
        if hasattr(obj, 'annotated_counter_count'):
            return int(obj.annotated_counter_count or 0)
        return obj.counters.count()


class ServiceCounterSerializer(serializers.ModelSerializer):
    """Serializer for physical/virtual service counters."""

    organization_name = serializers.CharField(
        source='organization.name', read_only=True
    )
    queue_count = serializers.SerializerMethodField()
    active_tokens_count = serializers.SerializerMethodField()
    assigned_staff_count = serializers.SerializerMethodField()

    class Meta:
        model = ServiceCounter
        fields = [
            'id',
            'organization',
            'organization_name',
            'name',
            'description',
            'is_active',
            'queue_count',
            'active_tokens_count',
            'assigned_staff_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'organization_name',
            'queue_count',
            'active_tokens_count',
            'assigned_staff_count',
            'created_at',
            'updated_at',
        ]

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError(
                'Counter name must be at least 2 characters long.'
            )
        return cleaned

    def validate(self, attrs):
        organization = attrs.get('organization') or (
            self.instance.organization if self.instance else None
        )
        name = attrs.get('name') or (
            self.instance.name if self.instance else None
        )
        if organization and name:
            dup_qs = ServiceCounter.objects.filter(
                organization=organization,
                name__iexact=name.strip(),
            )
            if self.instance:
                dup_qs = dup_qs.exclude(pk=self.instance.pk)
            if dup_qs.exists():
                raise serializers.ValidationError(
                    {'name': 'A counter with this name already exists in this organization.'}
                )
        return attrs

    def get_queue_count(self, obj: ServiceCounter) -> int:
        if hasattr(obj, 'annotated_queue_count'):
            return int(obj.annotated_queue_count or 0)
        return obj.queues.count()

    def get_active_tokens_count(self, obj: ServiceCounter) -> int:
        if hasattr(obj, 'annotated_active_tokens_count'):
            return int(obj.annotated_active_tokens_count or 0)
        return QueueToken.objects.filter(
            queue__counter=obj,
            status__in=[QueueToken.Status.WAITING, QueueToken.Status.SERVING],
        ).count()

    def get_assigned_staff_count(self, obj: ServiceCounter) -> int:
        if hasattr(obj, 'annotated_assigned_staff_count'):
            return int(obj.annotated_assigned_staff_count or 0)
        return obj.assigned_staff.filter(is_active=True).count()


class StaffMemberSerializer(serializers.ModelSerializer):
    """Serializer for managing organization staff and counter assignments."""

    organization_name = serializers.CharField(
        source='organization.name', read_only=True
    )
    password = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
        default='',
    )
    counter_details = serializers.SerializerMethodField()
    has_account = serializers.SerializerMethodField()

    class Meta:
        model = StaffMember
        fields = [
            'id',
            'organization',
            'organization_name',
            'user_id',
            'has_account',
            'full_name',
            'email',
            'password',
            'role',
            'counters',
            'counter_details',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'organization_name',
            'user_id',
            'has_account',
            'counter_details',
            'created_at',
            'updated_at',
        ]

    def validate_full_name(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError(
                'Staff name must be at least 2 characters long.'
            )
        return cleaned

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_password(self, value: str) -> str:
        if value:
            validate_password(value)
        return value

    def validate(self, attrs):
        organization = attrs.get('organization') or (
            self.instance.organization if self.instance else None
        )
        email = attrs.get('email') or (
            self.instance.email if self.instance else None
        )
        counters = attrs.get('counters')

        if organization and email:
            dup_qs = StaffMember.objects.filter(
                organization=organization,
                email__iexact=email,
            )
            if self.instance:
                dup_qs = dup_qs.exclude(pk=self.instance.pk)
            if dup_qs.exists():
                raise serializers.ValidationError(
                    {'email': 'This staff email is already added to this organization.'}
                )

        if organization and counters is not None:
            for counter in counters:
                if counter.organization_id != organization.id:
                    raise serializers.ValidationError(
                        {'counters': f'Counter "{counter.name}" belongs to another organization.'}
                    )

        return attrs

    def _resolve_or_create_user(self, email: str, full_name: str, password: str):
        existing_user = User.objects.filter(
            Q(email__iexact=email) | Q(username__iexact=email)
        ).first()
        if existing_user is not None:
            return existing_user
        if password:
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=full_name[:150],
            )
            UserProfile.objects.create(user=user, full_name=full_name)
            return user
        return None

    def create(self, validated_data):
        counters = validated_data.pop('counters', [])
        password = validated_data.pop('password', '')
        email = validated_data['email']
        full_name = validated_data['full_name']

        with transaction.atomic():
            linked_user = self._resolve_or_create_user(
                email=email,
                full_name=full_name,
                password=password,
            )
            staff = StaffMember.objects.create(
                user=linked_user,
                **validated_data,
            )
            if counters:
                staff.counters.set(counters)
        return staff

    def update(self, instance, validated_data):
        counters = validated_data.pop('counters', None)
        password = validated_data.pop('password', '')

        with transaction.atomic():
            for attr, val in validated_data.items():
                setattr(instance, attr, val)

            if instance.user is None:
                instance.user = self._resolve_or_create_user(
                    email=instance.email,
                    full_name=instance.full_name,
                    password=password,
                )
            elif password:
                instance.user.set_password(password)
                instance.user.save(update_fields=['password'])

            instance.save()
            if counters is not None:
                instance.counters.set(counters)
        return instance

    def get_counter_details(self, obj: StaffMember) -> list[dict]:
        return [
            {
                'id': c.id,
                'name': c.name,
                'is_active': c.is_active,
            }
            for c in obj.counters.all()
        ]

    def get_has_account(self, obj: StaffMember) -> bool:
        return obj.user_id is not None


class TokenHistorySerializer(serializers.ModelSerializer):
    """Serializer for token status transition history (safe for public tracking)."""

    counter_name = serializers.SerializerMethodField()

    class Meta:
        model = TokenHistory
        fields = [
            'id',
            'action',
            'from_status',
            'to_status',
            'counter_name',
            'note',
            'created_at',
        ]

    def get_counter_name(self, obj: TokenHistory) -> str | None:
        return obj.counter.name if obj.counter else None


class QueueTokenSerializer(serializers.ModelSerializer):
    """Serializer for authenticated queue tokens including tracking metrics and history."""

    queue_name = serializers.CharField(source='queue.name', read_only=True)
    organization_name = serializers.SerializerMethodField()
    served_by_counter_name = serializers.SerializerMethodField()
    tracking_path = serializers.SerializerMethodField()
    tracking_url = serializers.SerializerMethodField()
    tracking = serializers.SerializerMethodField()
    history = TokenHistorySerializer(many=True, read_only=True)

    class Meta:
        model = QueueToken
        fields = [
            'id',
            'tracking_token',
            'tracking_path',
            'tracking_url',
            'queue',
            'queue_name',
            'organization_name',
            'served_by_counter',
            'served_by_counter_name',
            'token_number',
            'token_code',
            'customer_name',
            'customer_phone',
            'status',
            'called_count',
            'joined_at',
            'served_at',
            'skipped_at',
            'recalled_at',
            'completed_at',
            'tracking',
            'history',
        ]
        read_only_fields = [
            'id',
            'tracking_token',
            'tracking_path',
            'tracking_url',
            'queue',
            'served_by_counter',
            'token_number',
            'token_code',
            'status',
            'called_count',
            'joined_at',
            'served_at',
            'skipped_at',
            'recalled_at',
            'completed_at',
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated:
            data.pop('customer_phone', None)
            data.pop('customer_email', None)
        if self.context.get('hide_tracking_secret'):
            for sensitive_key in (
                'tracking_token',
                'tracking_path',
                'tracking_url',
                'id',
                'queue',
                'served_by_counter',
            ):
                data.pop(sensitive_key, None)
        return data

    def get_organization_name(self, obj: QueueToken) -> str:
        if obj.queue.organization:
            return obj.queue.organization.name
        return 'WKBN'

    def get_served_by_counter_name(self, obj: QueueToken) -> str | None:
        return obj.served_by_counter.name if obj.served_by_counter else None

    def get_tracking_path(self, obj: QueueToken) -> str:
        return f'/track/{obj.tracking_token}'

    def get_tracking_url(self, obj: QueueToken) -> str:
        return build_public_app_url(self.get_tracking_path(obj))

    def get_tracking(self, obj: QueueToken) -> dict:
        return compute_token_tracking(obj)


class PublicDigitalTicketSerializer(serializers.ModelSerializer):
    """Privacy-safe digital ticket & live tracking serializer for public customers."""

    queue_name = serializers.CharField(source='queue.name', read_only=True)
    queue_public_slug = serializers.CharField(source='queue.public_slug', read_only=True)
    business_name = serializers.SerializerMethodField()
    business_logo_url = serializers.SerializerMethodField()
    counter_name = serializers.SerializerMethodField()
    tracking_path = serializers.SerializerMethodField()
    tracking_url = serializers.SerializerMethodField()
    last_updated = serializers.SerializerMethodField()
    tracking = serializers.SerializerMethodField()
    history = TokenHistorySerializer(many=True, read_only=True)
    notification_capabilities = serializers.SerializerMethodField()
    notification_preferences = serializers.SerializerMethodField()

    class Meta:
        model = QueueToken
        fields = [
            'tracking_token',
            'tracking_path',
            'tracking_url',
            'token_code',
            'token_number',
            'customer_name',
            'status',
            'called_count',
            'queue_name',
            'queue_public_slug',
            'business_name',
            'business_logo_url',
            'counter_name',
            'joined_at',
            'served_at',
            'skipped_at',
            'recalled_at',
            'completed_at',
            'last_updated',
            'tracking',
            'history',
            'notification_capabilities',
            'notification_preferences',
        ]

    def get_business_name(self, obj: QueueToken) -> str:
        return obj.queue.organization.name if obj.queue.organization else 'WKBN'

    def get_business_logo_url(self, obj: QueueToken) -> str:
        return resolve_org_logo_url(
            obj.queue.organization,
            request=self.context.get('request'),
        )

    def get_counter_name(self, obj: QueueToken) -> str | None:
        if obj.served_by_counter:
            return obj.served_by_counter.name
        if obj.queue.counter:
            return obj.queue.counter.name
        return None

    def get_tracking_path(self, obj: QueueToken) -> str:
        return f'/track/{obj.tracking_token}'

    def get_tracking_url(self, obj: QueueToken) -> str:
        return build_public_app_url(self.get_tracking_path(obj))

    def get_last_updated(self, obj: QueueToken) -> str:
        return timezone.now().isoformat()

    def get_tracking(self, obj: QueueToken) -> dict:
        return compute_token_tracking(obj)

    def get_notification_capabilities(self, obj: QueueToken) -> dict:
        return notification_service.get_capabilities()

    def get_notification_preferences(self, obj: QueueToken) -> dict:
        pref = notification_service.get_or_create_token_preference(obj)
        return CustomerNotificationPreferenceSerializer(pref).data


class PublicQueueDetailSerializer(serializers.ModelSerializer):
    """Privacy-safe public queue overview for customer joining pages."""

    business_name = serializers.SerializerMethodField()
    business_logo_url = serializers.SerializerMethodField()
    business_category = serializers.SerializerMethodField()
    organization_slug = serializers.SerializerMethodField()
    counter_name = serializers.SerializerMethodField()
    availability_status = serializers.SerializerMethodField()
    is_accepting_tokens = serializers.SerializerMethodField()
    waiting_count = serializers.SerializerMethodField()
    serving_count = serializers.SerializerMethodField()
    currently_serving = serializers.SerializerMethodField()
    active_counters_count = serializers.SerializerMethodField()
    estimated_wait_minutes = serializers.SerializerMethodField()
    is_estimate_approximate = serializers.SerializerMethodField()
    public_join_path = serializers.SerializerMethodField()
    last_updated = serializers.SerializerMethodField()

    class Meta:
        model = Queue
        fields = [
            'public_slug',
            'public_join_path',
            'name',
            'code_prefix',
            'description',
            'status',
            'availability_status',
            'is_accepting_tokens',
            'business_name',
            'business_logo_url',
            'business_category',
            'organization_slug',
            'counter_name',
            'max_capacity',
            'waiting_count',
            'serving_count',
            'currently_serving',
            'active_counters_count',
            'avg_service_minutes',
            'estimated_wait_minutes',
            'is_estimate_approximate',
            'last_updated',
        ]

    def get_business_name(self, obj: Queue) -> str:
        return obj.organization.name if obj.organization else 'WKBN'

    def get_business_logo_url(self, obj: Queue) -> str:
        return resolve_org_logo_url(
            obj.organization,
            request=self.context.get('request'),
        )

    def get_business_category(self, obj: Queue) -> str:
        return obj.organization.category if obj.organization else 'General Service'

    def get_organization_slug(self, obj: Queue) -> str:
        return obj.organization.slug if obj.organization else ''

    def get_counter_name(self, obj: Queue) -> str | None:
        return obj.counter.name if obj.counter else None

    def get_availability_status(self, obj: Queue) -> str:
        return compute_queue_availability(obj)

    def get_is_accepting_tokens(self, obj: Queue) -> bool:
        return self.get_availability_status(obj) == 'OPEN'

    def get_waiting_count(self, obj: Queue) -> int:
        return obj.tokens.filter(status=QueueToken.Status.WAITING).count()

    def get_serving_count(self, obj: Queue) -> int:
        return obj.tokens.filter(status=QueueToken.Status.SERVING).count()

    def get_currently_serving(self, obj: Queue) -> str | None:
        serving = (
            obj.tokens.filter(status=QueueToken.Status.SERVING)
            .order_by('-served_at', '-token_number')
            .first()
        )
        return serving.token_code if serving else None

    def get_active_counters_count(self, obj: Queue) -> int:
        return get_effective_active_counters(obj)

    def get_estimated_wait_minutes(self, obj: Queue) -> int:
        waiting = self.get_waiting_count(obj)
        serving = self.get_serving_count(obj)
        total_ahead = waiting + serving
        if total_ahead == 0:
            return 0
        active_counters = get_effective_active_counters(obj)
        return math.ceil((total_ahead * obj.avg_service_minutes) / active_counters)

    def get_is_estimate_approximate(self, obj: Queue) -> bool:
        return True

    def get_public_join_path(self, obj: Queue) -> str:
        return f'/q/{obj.public_slug}'

    def get_last_updated(self, obj: Queue) -> str:
        return timezone.now().isoformat()


class QueueSerializer(serializers.ModelSerializer):
    """Serializer for virtual queues with configuration, public URLs, and counts."""

    organization_name = serializers.SerializerMethodField()
    counter_name = serializers.SerializerMethodField()
    availability_status = serializers.SerializerMethodField()
    public_join_path = serializers.SerializerMethodField()
    public_join_url = serializers.SerializerMethodField()
    public_display_path = serializers.SerializerMethodField()
    waiting_count = serializers.SerializerMethodField()
    serving_count = serializers.SerializerMethodField()
    skipped_count = serializers.SerializerMethodField()
    completed_count = serializers.SerializerMethodField()
    active_counters_count = serializers.SerializerMethodField()
    currently_serving = serializers.SerializerMethodField()
    estimated_wait_minutes = serializers.SerializerMethodField()
    is_estimate_approximate = serializers.SerializerMethodField()

    class Meta:
        model = Queue
        fields = [
            'id',
            'organization',
            'organization_name',
            'counter',
            'counter_name',
            'name',
            'public_slug',
            'public_join_path',
            'public_join_url',
            'public_display_path',
            'code_prefix',
            'description',
            'status',
            'availability_status',
            'is_active',
            'max_capacity',
            'avg_service_minutes',
            'current_token_number',
            'next_token_number',
            'waiting_count',
            'serving_count',
            'skipped_count',
            'completed_count',
            'active_counters_count',
            'currently_serving',
            'estimated_wait_minutes',
            'is_estimate_approximate',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'public_slug',
            'public_join_path',
            'public_join_url',
            'public_display_path',
            'availability_status',
            'current_token_number',
            'next_token_number',
            'created_at',
            'updated_at',
        ]

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Queue name cannot be empty.')
        return cleaned

    def validate_code_prefix(self, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned or not re.match(r'^[A-Z0-9\-]{1,8}$', cleaned):
            raise serializers.ValidationError(
                'Token prefix must be 1–8 alphanumeric characters (or hyphen).'
            )
        return cleaned

    def validate_avg_service_minutes(self, value: int) -> int:
        if value < 1 or value > 240:
            raise serializers.ValidationError(
                'Service duration must be between 1 and 240 minutes.'
            )
        return value

    def validate_max_capacity(self, value: int | None) -> int | None:
        if value is not None and value < 1:
            raise serializers.ValidationError(
                'Maximum queue capacity must be at least 1.'
            )
        return value

    def validate(self, attrs):
        organization = attrs.get('organization') or (
            self.instance.organization if self.instance else None
        )
        counter = attrs.get('counter')
        if counter is not None and organization is not None:
            if counter.organization_id != organization.id:
                raise serializers.ValidationError(
                    {'counter': 'Selected counter belongs to a different organization.'}
                )
        return attrs

    def get_organization_name(self, obj: Queue) -> str:
        return obj.organization.name if obj.organization else 'WKBN'

    def get_counter_name(self, obj: Queue) -> str | None:
        return obj.counter.name if obj.counter else None

    def get_availability_status(self, obj: Queue) -> str:
        return compute_queue_availability(obj)

    def get_public_join_path(self, obj: Queue) -> str:
        return f'/q/{obj.public_slug}'

    def get_public_join_url(self, obj: Queue) -> str:
        return build_public_app_url(self.get_public_join_path(obj))

    def get_public_display_path(self, obj: Queue) -> str:
        if obj.organization:
            return f'/display/{obj.organization.slug}'
        return ''

    def get_waiting_count(self, obj: Queue) -> int:
        if hasattr(obj, 'annotated_waiting_count'):
            return int(obj.annotated_waiting_count or 0)
        return obj.tokens.filter(status=QueueToken.Status.WAITING).count()

    def get_serving_count(self, obj: Queue) -> int:
        if hasattr(obj, 'annotated_serving_count'):
            return int(obj.annotated_serving_count or 0)
        return obj.tokens.filter(status=QueueToken.Status.SERVING).count()

    def get_skipped_count(self, obj: Queue) -> int:
        if hasattr(obj, 'annotated_skipped_count'):
            return int(obj.annotated_skipped_count or 0)
        return obj.tokens.filter(status=QueueToken.Status.SKIPPED).count()

    def get_completed_count(self, obj: Queue) -> int:
        if hasattr(obj, 'annotated_completed_count'):
            return int(obj.annotated_completed_count or 0)
        return obj.tokens.filter(status=QueueToken.Status.COMPLETED).count()

    def get_active_counters_count(self, obj: Queue) -> int:
        return get_effective_active_counters(obj)

    def get_currently_serving(self, obj: Queue) -> str | None:
        if hasattr(obj, 'annotated_currently_serving'):
            return obj.annotated_currently_serving
        serving = (
            obj.tokens.filter(status=QueueToken.Status.SERVING)
            .order_by('-served_at', '-token_number')
            .first()
        )
        return serving.token_code if serving else None

    def get_estimated_wait_minutes(self, obj: Queue) -> int:
        waiting = self.get_waiting_count(obj)
        has_serving = self.get_serving_count(obj)
        total_ahead = waiting + has_serving
        if total_ahead == 0:
            return 0
        active_counters = self.get_active_counters_count(obj)
        return math.ceil((total_ahead * obj.avg_service_minutes) / active_counters)

    def get_is_estimate_approximate(self, obj: Queue) -> bool:
        return True


class CustomerNotificationPreferenceSerializer(serializers.ModelSerializer):
    """Privacy-safe serializer for customer alert consent and preferences."""

    has_email = serializers.SerializerMethodField()
    has_phone = serializers.SerializerMethodField()
    masked_email = serializers.SerializerMethodField()
    masked_phone = serializers.SerializerMethodField()
    customer_email = serializers.EmailField(
        write_only=True, required=False, allow_blank=True
    )
    customer_phone = serializers.CharField(
        write_only=True, required=False, allow_blank=True, max_length=24
    )

    class Meta:
        model = CustomerNotificationPreference
        fields = [
            'email_opt_in',
            'sms_opt_in',
            'queue_status_updates',
            'approaching_turn_alerts',
            'token_called_alerts',
            'has_email',
            'has_phone',
            'masked_email',
            'masked_phone',
            'customer_email',
            'customer_phone',
            'updated_at',
        ]
        read_only_fields = ['updated_at']

    def get_has_email(self, obj: CustomerNotificationPreference) -> bool:
        return bool((obj.token.customer_email or '').strip())

    def get_has_phone(self, obj: CustomerNotificationPreference) -> bool:
        return bool((obj.token.customer_phone or '').strip())

    def get_masked_email(self, obj: CustomerNotificationPreference) -> str:
        return mask_email(obj.token.customer_email)

    def get_masked_phone(self, obj: CustomerNotificationPreference) -> str:
        return mask_phone_number(obj.token.customer_phone)

    def validate(self, attrs):
        token = self.instance.token if self.instance else None
        raw_email = attrs.get('customer_email')
        raw_phone = attrs.get('customer_phone')

        effective_email = (
            raw_email.strip()
            if raw_email is not None
            else (token.customer_email if token else '')
        )
        effective_phone = (
            raw_phone.strip()
            if raw_phone is not None
            else (token.customer_phone if token else '')
        )

        next_email_opt_in = attrs.get(
            'email_opt_in',
            self.instance.email_opt_in if self.instance else False,
        )
        next_sms_opt_in = attrs.get(
            'sms_opt_in',
            self.instance.sms_opt_in if self.instance else False,
        )

        if next_email_opt_in and not effective_email:
            raise serializers.ValidationError(
                {'customer_email': 'Provide an email address to enable Email alerts.'}
            )
        if raw_phone is not None and raw_phone.strip():
            try:
                attrs['customer_phone'] = normalize_phone_e164(raw_phone)
                effective_phone = attrs['customer_phone']
            except ValueError as exc:
                raise serializers.ValidationError({'customer_phone': str(exc)})
        elif next_sms_opt_in:
            if not effective_phone:
                raise serializers.ValidationError(
                    {'customer_phone': 'Provide an international phone number to enable SMS alerts.'}
                )
            try:
                normalized_existing = normalize_phone_e164(effective_phone)
                if token and normalized_existing != token.customer_phone:
                    attrs['customer_phone'] = normalized_existing
            except ValueError as exc:
                raise serializers.ValidationError({'customer_phone': str(exc)})
        return attrs

    def update(self, instance, validated_data):
        new_email = validated_data.pop('customer_email', None)
        new_phone = validated_data.pop('customer_phone', None)
        token_fields = []
        if new_email is not None:
            instance.token.customer_email = new_email.strip()
            token_fields.append('customer_email')
        if new_phone is not None:
            instance.token.customer_phone = new_phone.strip()
            token_fields.append('customer_phone')
        if token_fields:
            instance.token.save(update_fields=token_fields)
        return super().update(instance, validated_data)


class JoinQueueSerializer(serializers.Serializer):
    """Input serializer when a customer joins a virtual queue."""

    customer_name = serializers.CharField(max_length=120, trim_whitespace=True)
    customer_phone = serializers.CharField(
        max_length=24,
        required=False,
        allow_blank=True,
        default='',
        trim_whitespace=True,
    )
    customer_email = serializers.EmailField(
        required=False,
        allow_blank=True,
        default='',
        trim_whitespace=True,
    )
    email_opt_in = serializers.BooleanField(required=False, default=False)
    sms_opt_in = serializers.BooleanField(required=False, default=False)
    queue_status_updates = serializers.BooleanField(required=False, default=True)
    approaching_turn_alerts = serializers.BooleanField(required=False, default=True)
    token_called_alerts = serializers.BooleanField(required=False, default=True)
    client_request_id = serializers.CharField(
        max_length=64,
        required=False,
        allow_blank=True,
        allow_null=True,
        default=None,
        trim_whitespace=True,
    )

    def validate_customer_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Customer name cannot be empty.')
        return cleaned

    def validate(self, attrs):
        email = (attrs.get('customer_email') or '').strip()
        phone = (attrs.get('customer_phone') or '').strip()
        attrs['customer_email'] = email
        attrs['customer_phone'] = phone

        if attrs.get('email_opt_in') and not email:
            raise serializers.ValidationError(
                {'customer_email': 'Email address is required when Email notifications are enabled.'}
            )
        if attrs.get('sms_opt_in'):
            if not phone:
                raise serializers.ValidationError(
                    {'customer_phone': 'Phone number is required when SMS notifications are enabled.'}
                )
            try:
                attrs['customer_phone'] = normalize_phone_e164(phone)
            except ValueError as exc:
                raise serializers.ValidationError({'customer_phone': str(exc)})
        elif phone:
            try:
                attrs['customer_phone'] = normalize_phone_e164(phone)
            except ValueError:
                # Preserve tolerant formatting if customer did not opt in to SMS delivery
                pass
        return attrs


class NotificationEventSerializer(serializers.ModelSerializer):
    """Serializer for recorded customer notification events & delivery monitoring (PII-free)."""

    token_code = serializers.CharField(source='token.token_code', read_only=True, default='')
    queue_name = serializers.CharField(source='queue.name', read_only=True)
    retry_eligible = serializers.SerializerMethodField()

    class Meta:
        model = NotificationEvent
        fields = [
            'id',
            'organization',
            'token_code',
            'queue_name',
            'event_type',
            'channel',
            'delivery_status',
            'provider_name',
            'provider_message_id',
            'subject',
            'message_preview',
            'detail_message',
            'failure_reason',
            'attempt_count',
            'max_attempts',
            'next_retry_at',
            'last_attempt_at',
            'retry_eligible',
            'created_at',
        ]

    def get_retry_eligible(self, obj: NotificationEvent) -> bool:
        return (
            obj.channel in (NotificationEvent.Channel.EMAIL, NotificationEvent.Channel.SMS)
            and obj.delivery_status
            in (
                NotificationEvent.DeliveryStatus.FAILED,
                NotificationEvent.DeliveryStatus.NOT_CONFIGURED,
            )
            and obj.attempt_count < obj.max_attempts
        )


class InAppNotificationSerializer(serializers.ModelSerializer):
    """Serializer for authenticated user in-app notification center items."""

    queue_name = serializers.CharField(source='queue.name', read_only=True, default='')
    token_code = serializers.CharField(source='token.token_code', read_only=True, default='')

    class Meta:
        model = InAppNotification
        fields = [
            'id',
            'organization',
            'queue',
            'queue_name',
            'token_code',
            'category',
            'title',
            'message',
            'action_tab',
            'is_read',
            'read_at',
            'created_at',
        ]
        read_only_fields = fields


class OrganizationNotificationSettingsSerializer(serializers.ModelSerializer):
    """Business notification channel, event, and retry settings (no secrets exposed)."""

    organization_name = serializers.CharField(source='organization.name', read_only=True)
    provider_capabilities = serializers.SerializerMethodField()

    class Meta:
        model = OrganizationNotificationSettings
        fields = [
            'id',
            'organization',
            'organization_name',
            'email_enabled',
            'sms_enabled',
            'in_app_enabled',
            'enabled_events',
            'approaching_turn_threshold',
            'max_retry_attempts',
            'retry_backoff_seconds',
            'provider_capabilities',
            'updated_at',
        ]
        read_only_fields = ['id', 'organization', 'organization_name', 'provider_capabilities', 'updated_at']

    def validate_approaching_turn_threshold(self, value: int) -> int:
        if value < 0 or value > 10:
            raise serializers.ValidationError('Approaching turn threshold must be between 0 and 10.')
        return value

    def validate_max_retry_attempts(self, value: int) -> int:
        if value < 1 or value > 10:
            raise serializers.ValidationError('Max retry attempts must be between 1 and 10.')
        return value

    def validate_retry_backoff_seconds(self, value: int) -> int:
        if value < 10 or value > 3600:
            raise serializers.ValidationError('Retry backoff must be between 10 and 3600 seconds.')
        return value

    def validate_enabled_events(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError('enabled_events must be a mapping of channel to event list.')
        valid_channels = {'EMAIL', 'SMS', 'IN_APP'}
        valid_events = {choice[0] for choice in NotificationEvent.EventType.choices}
        cleaned = {}
        for ch, ev_list in value.items():
            if ch not in valid_channels:
                raise serializers.ValidationError(f'Unsupported notification channel "{ch}".')
            if not isinstance(ev_list, list):
                raise serializers.ValidationError(f'Events for "{ch}" must be a list.')
            deduped = []
            for ev in ev_list:
                if ev not in valid_events:
                    raise serializers.ValidationError(f'Unsupported notification event "{ev}".')
                if ev not in deduped:
                    deduped.append(ev)
            cleaned[ch] = deduped
        return cleaned

    def get_provider_capabilities(self, obj: OrganizationNotificationSettings) -> dict:
        return notification_service.get_capabilities()
