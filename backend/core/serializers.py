"""DRF serializers for Wait Ko Bolo NO (WKBN) API."""

import os
import re

from rest_framework import serializers

from .models import Organization, Queue, QueueToken

PHONE_PATTERN = re.compile(r'^[0-9+\-\s()]{7,20}$')
ALLOWED_LOGO_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg'}
MAX_LOGO_BYTES = 2 * 1024 * 1024


def compute_token_tracking(token: QueueToken) -> dict:
    """Compute live position ahead and estimated wait time for a token."""
    queue = token.queue
    serving_token = (
        queue.tokens.filter(status=QueueToken.Status.SERVING)
        .order_by('-served_at', '-token_number')
        .first()
    )

    if token.status == QueueToken.Status.WAITING:
        ahead_count = queue.tokens.filter(
            status=QueueToken.Status.WAITING,
            token_number__lt=token.token_number,
        ).count()
        position_ahead = ahead_count + (1 if serving_token else 0)
        estimated_wait_minutes = position_ahead * queue.avg_service_minutes
    else:
        position_ahead = 0
        estimated_wait_minutes = 0

    return {
        'position_ahead': position_ahead,
        'estimated_wait_minutes': estimated_wait_minutes,
        'currently_serving_code': serving_token.token_code if serving_token else None,
    }


class OrganizationSerializer(serializers.ModelSerializer):
    """Serializer for business/service organizations and onboarding profiles."""

    owner_id = serializers.IntegerField(read_only=True)
    queue_count = serializers.SerializerMethodField()
    waiting_count = serializers.SerializerMethodField()
    logo_display_url = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = [
            'id',
            'owner_id',
            'name',
            'slug',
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
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'owner_id',
            'slug',
            'logo_display_url',
            'queue_count',
            'waiting_count',
            'created_at',
            'updated_at',
        ]

    def to_internal_value(self, data):
        # DRF treats omitted BooleanFields in multipart QueryDicts as False.
        # Preserve model defaults on create and existing values on partial PATCH.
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

    def validate_logo_file(self, value):
        if not value:
            return value
        _, ext = os.path.splitext(value.name.lower())
        if ext not in ALLOWED_LOGO_EXTENSIONS:
            raise serializers.ValidationError(
                'Logo must be a PNG, JPG, JPEG, WEBP, GIF, or SVG image.'
            )
        if value.size > MAX_LOGO_BYTES:
            raise serializers.ValidationError(
                'Logo file size must not exceed 2 MB.'
            )
        return value

    def get_logo_display_url(self, obj: Organization) -> str:
        if obj.logo_file:
            url = obj.logo_file.url
            request = self.context.get('request')
            return request.build_absolute_uri(url) if request else url
        return obj.logo or ''

    def get_queue_count(self, obj: Organization) -> int:
        return obj.queues.count()

    def get_waiting_count(self, obj: Organization) -> int:
        return QueueToken.objects.filter(
            queue__organization=obj,
            status=QueueToken.Status.WAITING,
        ).count()


class QueueTokenSerializer(serializers.ModelSerializer):
    """Serializer for queue tokens including live tracking metrics."""

    queue_name = serializers.CharField(source='queue.name', read_only=True)
    organization_name = serializers.SerializerMethodField()
    tracking = serializers.SerializerMethodField()

    class Meta:
        model = QueueToken
        fields = [
            'id',
            'queue',
            'queue_name',
            'organization_name',
            'token_number',
            'token_code',
            'customer_name',
            'customer_phone',
            'status',
            'joined_at',
            'served_at',
            'completed_at',
            'tracking',
        ]
        read_only_fields = [
            'id',
            'queue',
            'token_number',
            'token_code',
            'status',
            'joined_at',
            'served_at',
            'completed_at',
        ]

    def get_organization_name(self, obj: QueueToken) -> str:
        if obj.queue.organization:
            return obj.queue.organization.name
        return 'WKBN'

    def get_tracking(self, obj: QueueToken) -> dict:
        return compute_token_tracking(obj)


class QueueSerializer(serializers.ModelSerializer):
    """Serializer for virtual queues with live summary counts."""

    organization_name = serializers.SerializerMethodField()
    waiting_count = serializers.SerializerMethodField()
    currently_serving = serializers.SerializerMethodField()
    estimated_wait_minutes = serializers.SerializerMethodField()

    class Meta:
        model = Queue
        fields = [
            'id',
            'organization',
            'organization_name',
            'name',
            'code_prefix',
            'description',
            'status',
            'avg_service_minutes',
            'current_token_number',
            'next_token_number',
            'waiting_count',
            'currently_serving',
            'estimated_wait_minutes',
            'created_at',
        ]
        read_only_fields = [
            'id',
            'current_token_number',
            'next_token_number',
            'created_at',
        ]

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Queue name cannot be empty.')
        return cleaned

    def validate_avg_service_minutes(self, value: int) -> int:
        if value < 1 or value > 240:
            raise serializers.ValidationError(
                'Service duration must be between 1 and 240 minutes.'
            )
        return value

    def get_organization_name(self, obj: Queue) -> str:
        return obj.organization.name if obj.organization else 'WKBN'

    def get_waiting_count(self, obj: Queue) -> int:
        return obj.tokens.filter(status=QueueToken.Status.WAITING).count()

    def get_currently_serving(self, obj: Queue) -> str | None:
        serving = (
            obj.tokens.filter(status=QueueToken.Status.SERVING)
            .order_by('-served_at', '-token_number')
            .first()
        )
        return serving.token_code if serving else None

    def get_estimated_wait_minutes(self, obj: Queue) -> int:
        waiting = self.get_waiting_count(obj)
        has_serving = 1 if self.get_currently_serving(obj) else 0
        return (waiting + has_serving) * obj.avg_service_minutes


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

    def validate_customer_name(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError('Customer name cannot be empty.')
        return value.strip()
