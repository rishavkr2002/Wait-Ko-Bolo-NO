"""API views for Wait Ko Bolo NO (WKBN) queue, organization, and public customer APIs."""

from datetime import timedelta

from django.db import connection, transaction
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    CustomerNotificationPreference,
    NotificationEvent,
    Organization,
    Queue,
    QueueToken,
    ServiceCounter,
    StaffMember,
    TokenHistory,
)
from .notifications import notification_service
from .pagination import OptionalPageNumberPagination
from .permissions import (
    CanOperateQueue,
    IsCounterOwnerOrMemberReadOnly,
    IsOrganizationOwner,
    IsQueueOwner,
    IsStaffOrganizationOwner,
    get_active_staff_membership,
    user_can_manage_queues,
    user_can_view_organization,
    user_owns_organization,
)
from .querysets import (
    annotate_counter_queryset,
    annotate_organization_queryset,
    annotate_queue_queryset,
)
from .serializers import (
    JoinQueueSerializer,
    NotificationEventSerializer,
    OrganizationSerializer,
    PublicDigitalTicketSerializer,
    PublicQueueDetailSerializer,
    QueueSerializer,
    QueueTokenSerializer,
    ServiceCounterSerializer,
    StaffMemberSerializer,
    compute_queue_availability,
    resolve_org_logo_url,
)
from .throttles import (
    PublicJoinRateThrottle,
    PublicTrackRateThrottle,
    SensitiveWriteThrottle,
)


class SensitiveWriteThrottleMixin:
    """Apply user-scoped rate limiting to state-changing management operations."""

    def get_throttles(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            return [SensitiveWriteThrottle()]
        return super().get_throttles()


def _accessible_org_filter(user) -> Q:
    return Q(owner=user) | Q(staff_members__user=user, staff_members__is_active=True)


def _issue_queue_token(queue_lookup: dict, validated_data: dict) -> tuple[QueueToken, bool]:
    """Atomically issue a sequential token or return existing token for duplicate submissions."""
    customer_name = validated_data['customer_name']
    customer_phone = validated_data.get('customer_phone', '')
    customer_email = validated_data.get('customer_email', '')
    raw_request_id = validated_data.get('client_request_id')
    client_request_id = raw_request_id.strip() if raw_request_id else None
    if client_request_id == '':
        client_request_id = None

    with transaction.atomic():
        queue = get_object_or_404(
            Queue.objects.select_related('organization', 'counter').select_for_update(),
            **queue_lookup,
        )

        # Idempotent retry check via client_request_id
        if client_request_id:
            existing = queue.tokens.filter(
                client_request_id=client_request_id
            ).first()
            if existing is not None:
                return existing, True

        # Guard rapid accidental double-submit with identical name & phone
        recent_cutoff = timezone.now() - timedelta(seconds=5)
        recent_duplicate = (
            queue.tokens.filter(
                status=QueueToken.Status.WAITING,
                customer_name__iexact=customer_name,
                customer_phone=customer_phone,
                joined_at__gte=recent_cutoff,
            )
            .order_by('-joined_at')
            .first()
        )
        if recent_duplicate is not None:
            return recent_duplicate, True

        if queue.organization and (
            not queue.organization.is_active
            or not queue.organization.accepting_walkins
        ):
            raise ValidationError(
                {
                    'detail': f'"{queue.organization.name}" is currently not accepting new queue entries.'
                }
            )
        if not queue.is_active:
            raise ValidationError(
                {'detail': f'Queue "{queue.name}" is currently inactive.'}
            )
        if queue.status != Queue.Status.OPEN:
            raise ValidationError(
                {
                    'detail': f'Queue "{queue.name}" is currently {queue.status.lower()} and not accepting new tokens.'
                }
            )

        if queue.max_capacity is not None:
            waiting_count = queue.tokens.filter(
                status=QueueToken.Status.WAITING
            ).count()
            if waiting_count >= queue.max_capacity:
                raise ValidationError(
                    {
                        'detail': f'Queue "{queue.name}" has reached its maximum capacity of {queue.max_capacity}.'
                    }
                )

        token_number = queue.next_token_number
        token_code = queue.format_token_code(token_number)
        queue.next_token_number = token_number + 1
        queue.save(update_fields=['next_token_number', 'updated_at'])

        token = QueueToken.objects.create(
            queue=queue,
            client_request_id=client_request_id,
            token_number=token_number,
            token_code=token_code,
            customer_name=customer_name,
            customer_phone=customer_phone,
            customer_email=customer_email,
        )
        CustomerNotificationPreference.objects.create(
            token=token,
            email_opt_in=bool(validated_data.get('email_opt_in', False)),
            sms_opt_in=bool(validated_data.get('sms_opt_in', False)),
            queue_status_updates=bool(validated_data.get('queue_status_updates', True)),
            approaching_turn_alerts=bool(validated_data.get('approaching_turn_alerts', True)),
            token_called_alerts=bool(validated_data.get('token_called_alerts', True)),
        )
        TokenHistory.objects.create(
            token=token,
            action=TokenHistory.Action.JOINED,
            from_status='',
            to_status=QueueToken.Status.WAITING,
            note=f'Joined queue {queue.name}',
        )
        notification_service.handle_queue_joined(token)

    return token, False


class HealthCheckView(APIView):
    """Public health check endpoint verifying backend API and SQLite connectivity."""

    permission_classes = [AllowAny]

    def get(self, request):
        db_status = 'ok'
        active_queues_count = 0
        waiting_tokens_count = 0
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1;')
                cursor.fetchone()
            active_queues_count = Queue.objects.filter(
                status=Queue.Status.OPEN,
                is_active=True,
            ).count()
            waiting_tokens_count = QueueToken.objects.filter(
                status=QueueToken.Status.WAITING
            ).count()
        except Exception:
            db_status = 'error'

        http_status = (
            status.HTTP_200_OK
            if db_status == 'ok'
            else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        return Response(
            {
                'status': 'ok' if db_status == 'ok' else 'degraded',
                'service': 'Wait Ko Bolo NO',
                'short_name': 'WKBN',
                'tagline': 'Wait Less. Live More.',
                'version': '0.4.0',
                'database': db_status,
                'active_queues_count': active_queues_count,
                'waiting_tokens_count': waiting_tokens_count,
            },
            status=http_status,
        )


class OrganizationListCreateView(SensitiveWriteThrottleMixin, generics.ListCreateAPIView):
    """List accessible organizations or create a new owned organization."""

    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        return annotate_organization_queryset(
            Organization.objects.filter(_accessible_org_filter(self.request.user))
            .distinct()
            .order_by('name', 'id')
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class OrganizationDetailView(SensitiveWriteThrottleMixin, generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, or delete an organization (owner to modify, staff read-only)."""

    queryset = annotate_organization_queryset(Organization.objects.all())
    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated, IsOrganizationOwner]


class ServiceCounterListCreateView(SensitiveWriteThrottleMixin, generics.ListCreateAPIView):
    """List organization service counters or create a counter (owner only)."""

    serializer_class = ServiceCounterSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        queryset = annotate_counter_queryset(
            ServiceCounter.objects.filter(
                Q(organization__owner=self.request.user)
                | Q(
                    organization__staff_members__user=self.request.user,
                    organization__staff_members__is_active=True,
                )
            ).distinct()
        )
        organization_id = self.request.query_params.get('organization')
        if organization_id:
            if not organization_id.isdigit():
                return queryset.none()
            org = get_object_or_404(Organization, pk=int(organization_id))
            if not user_can_view_organization(self.request.user, org):
                raise PermissionDenied(
                    'You do not have permission to view counters for this organization.'
                )
            queryset = queryset.filter(organization_id=org.id)
        return queryset

    def perform_create(self, serializer):
        organization = serializer.validated_data['organization']
        if not user_owns_organization(self.request.user, organization):
            raise PermissionDenied(
                'Only the organization owner can create service counters.'
            )
        serializer.save()


class ServiceCounterDetailView(SensitiveWriteThrottleMixin, generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, edit, activate/deactivate, or safely delete a service counter."""

    queryset = annotate_counter_queryset(ServiceCounter.objects.all())
    serializer_class = ServiceCounterSerializer
    permission_classes = [IsAuthenticated, IsCounterOwnerOrMemberReadOnly]

    def destroy(self, request, *args, **kwargs):
        counter = self.get_object()
        has_active_tokens = QueueToken.objects.filter(
            queue__counter=counter,
            status__in=[QueueToken.Status.WAITING, QueueToken.Status.SERVING],
        ).exists()
        if has_active_tokens:
            return Response(
                {
                    'detail': (
                        f'Cannot delete counter "{counter.name}" because linked queues '
                        'still have active waiting or serving tokens. Reassign those queues '
                        'or complete active tokens first.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)


class StaffMemberListCreateView(SensitiveWriteThrottleMixin, generics.ListCreateAPIView):
    """List or add staff members for organizations owned by the current user."""

    serializer_class = StaffMemberSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        queryset = (
            StaffMember.objects.select_related('organization', 'user')
            .prefetch_related('counters')
            .filter(organization__owner=self.request.user)
        )
        organization_id = self.request.query_params.get('organization')
        if organization_id:
            if not organization_id.isdigit():
                return queryset.none()
            org = get_object_or_404(Organization, pk=int(organization_id))
            if not user_owns_organization(self.request.user, org):
                raise PermissionDenied(
                    'Only the organization owner can view staff members.'
                )
            queryset = queryset.filter(organization_id=org.id)
        return queryset

    def perform_create(self, serializer):
        organization = serializer.validated_data['organization']
        if not user_owns_organization(self.request.user, organization):
            raise PermissionDenied(
                'Only the organization owner can add staff members.'
            )
        serializer.save()


class StaffMemberDetailView(SensitiveWriteThrottleMixin, generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update role/counters, or remove a staff member (owner only)."""

    queryset = (
        StaffMember.objects.select_related('organization', 'user')
        .prefetch_related('counters')
        .all()
    )
    serializer_class = StaffMemberSerializer
    permission_classes = [IsAuthenticated, IsStaffOrganizationOwner]


class QueueListCreateView(SensitiveWriteThrottleMixin, generics.ListCreateAPIView):
    """List accessible queues or create a new queue (owner or manager)."""

    serializer_class = QueueSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        queryset = annotate_queue_queryset(
            Queue.objects.filter(
                Q(organization__owner=self.request.user)
                | Q(
                    organization__staff_members__user=self.request.user,
                    organization__staff_members__is_active=True,
                )
            ).distinct()
        )
        organization_id = self.request.query_params.get('organization')
        if organization_id:
            if not organization_id.isdigit():
                return queryset.none()
            org = get_object_or_404(Organization, pk=int(organization_id))
            if not user_can_view_organization(self.request.user, org):
                raise PermissionDenied(
                    'You do not have permission to view queues for this organization.'
                )
            queryset = queryset.filter(organization_id=org.id)
        return queryset

    def perform_create(self, serializer):
        organization = serializer.validated_data.get('organization')
        if organization is not None:
            if not user_can_manage_queues(self.request.user, organization):
                raise PermissionDenied(
                    'You do not have permission to create queues for this organization.'
                )
        else:
            organization = Organization.objects.filter(
                owner=self.request.user,
            ).first()
            if organization is None:
                display_name = (
                    self.request.user.get_full_name()
                    or self.request.user.email
                    or self.request.user.username
                )
                organization = Organization.objects.create(
                    owner=self.request.user,
                    name=f"{display_name}'s Organization",
                )

        counter = serializer.validated_data.get('counter')
        if counter is not None and counter.organization_id != organization.id:
            raise ValidationError(
                {'counter': 'Selected counter belongs to a different organization.'}
            )

        avg_minutes = serializer.validated_data.get('avg_service_minutes')
        if avg_minutes is None:
            serializer.save(
                organization=organization,
                avg_service_minutes=organization.default_avg_service_minutes,
            )
        else:
            serializer.save(organization=organization)


class QueueDetailView(SensitiveWriteThrottleMixin, generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, configure, or delete an organization queue."""

    queryset = annotate_queue_queryset(Queue.objects.all())
    serializer_class = QueueSerializer
    permission_classes = [IsAuthenticated, IsQueueOwner]

    def retrieve(self, request, *args, **kwargs):
        queue = self.get_object()
        queue_data = self.get_serializer(queue).data
        context = {'request': request}

        active_tokens = (
            queue.tokens.filter(
                status__in=[QueueToken.Status.SERVING, QueueToken.Status.WAITING]
            )
            .select_related('queue', 'queue__organization', 'served_by_counter')
            .prefetch_related('history__counter')
            .order_by('token_number')[:250]
        )
        skipped_tokens = (
            queue.tokens.filter(status=QueueToken.Status.SKIPPED)
            .select_related('queue', 'queue__organization', 'served_by_counter')
            .prefetch_related('history__counter')
            .order_by('-skipped_at', 'token_number')[:50]
        )
        recent_completed = (
            queue.tokens.filter(status=QueueToken.Status.COMPLETED)
            .select_related('queue', 'queue__organization', 'served_by_counter')
            .prefetch_related('history__counter')
            .order_by('-completed_at', '-token_number')[:10]
        )

        queue_data['active_tokens'] = QueueTokenSerializer(
            active_tokens, many=True, context=context
        ).data
        queue_data['skipped_tokens'] = QueueTokenSerializer(
            skipped_tokens, many=True, context=context
        ).data
        queue_data['recent_completed_tokens'] = QueueTokenSerializer(
            recent_completed, many=True, context=context
        ).data
        return Response(queue_data)


class QueuePauseView(APIView):
    """Pause a queue so no new customers can join while paused."""

    permission_classes = [IsAuthenticated, IsQueueOwner]

    def post(self, request, pk: int):
        queue = get_object_or_404(
            Queue.objects.select_related('organization', 'counter'), pk=pk
        )
        self.check_object_permissions(request, queue)
        with transaction.atomic():
            locked = get_object_or_404(
                Queue.objects.select_related('organization', 'counter').select_for_update(),
                pk=pk,
            )
            prev_status = locked.status
            locked.status = Queue.Status.PAUSED
            locked.save(update_fields=['status', 'updated_at'])
            if prev_status != Queue.Status.PAUSED:
                notification_service.handle_queue_status_changed(
                    locked, Queue.Status.PAUSED
                )
        return Response(
            QueueSerializer(locked, context={'request': request}).data,
            status=status.HTTP_200_OK,
        )


class QueueResumeView(APIView):
    """Resume a paused or closed queue to OPEN status."""

    permission_classes = [IsAuthenticated, IsQueueOwner]

    def post(self, request, pk: int):
        queue = get_object_or_404(
            Queue.objects.select_related('organization', 'counter'), pk=pk
        )
        self.check_object_permissions(request, queue)
        with transaction.atomic():
            locked = get_object_or_404(
                Queue.objects.select_related('organization', 'counter').select_for_update(),
                pk=pk,
            )
            prev_status = locked.status
            locked.status = Queue.Status.OPEN
            locked.save(update_fields=['status', 'updated_at'])
            if prev_status != Queue.Status.OPEN:
                notification_service.handle_queue_status_changed(
                    locked, Queue.Status.OPEN
                )
        return Response(
            QueueSerializer(locked, context={'request': request}).data,
            status=status.HTTP_200_OK,
        )


class JoinQueueView(APIView):
    """Allow a customer or operator to join an open queue by numeric ID."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicJoinRateThrottle]

    def post(self, request, pk: int):
        serializer = JoinQueueSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token, duplicate_prevented = _issue_queue_token(
            {'pk': pk},
            serializer.validated_data,
        )
        return Response(
            QueueTokenSerializer(token, context={'request': request}).data,
            status=(
                status.HTTP_200_OK
                if duplicate_prevented
                else status.HTTP_201_CREATED
            ),
        )


def _resolve_operating_counter(request, queue: Queue):
    """Resolve optional counter_id for call-next and verify staff assignment."""
    raw_counter_id = request.data.get('counter_id') if hasattr(request, 'data') else None
    if raw_counter_id in (None, ''):
        return queue.counter
    if not str(raw_counter_id).isdigit():
        raise ValidationError({'counter_id': 'Invalid counter ID.'})

    counter = get_object_or_404(ServiceCounter, pk=int(raw_counter_id))
    if counter.organization_id != queue.organization_id:
        raise PermissionDenied('Counter belongs to another organization.')
    if not counter.is_active:
        raise ValidationError({'counter_id': f'Counter "{counter.name}" is inactive.'})

    if not user_can_manage_queues(request.user, queue.organization):
        staff = get_active_staff_membership(request.user, queue.organization)
        if not staff or not staff.counters.filter(pk=counter.pk).exists():
            raise PermissionDenied('You are not assigned to this service counter.')
    return counter


class CallNextTokenView(APIView):
    """Atomically advance a queue by completing current serving token and calling next."""

    permission_classes = [IsAuthenticated, CanOperateQueue]

    def post(self, request, pk: int):
        queue_obj = get_object_or_404(
            Queue.objects.select_related('organization', 'counter'),
            pk=pk,
        )
        self.check_object_permissions(request, queue_obj)
        operating_counter = _resolve_operating_counter(request, queue_obj)

        with transaction.atomic():
            queue = get_object_or_404(Queue.objects.select_for_update(), pk=pk)
            now = timezone.now()

            current_serving = (
                queue.tokens.select_for_update()
                .filter(status=QueueToken.Status.SERVING)
                .order_by('token_number')
                .first()
            )
            if current_serving:
                current_serving.status = QueueToken.Status.COMPLETED
                current_serving.completed_at = now
                current_serving.save(update_fields=['status', 'completed_at'])
                TokenHistory.objects.create(
                    token=current_serving,
                    counter=current_serving.served_by_counter or operating_counter,
                    actor=request.user,
                    action=TokenHistory.Action.COMPLETED,
                    from_status=QueueToken.Status.SERVING,
                    to_status=QueueToken.Status.COMPLETED,
                    note='Completed automatically on next call',
                )
                notification_service.record_token_event(
                    current_serving,
                    NotificationEvent.EventType.TOKEN_COMPLETED,
                )

            next_waiting = (
                queue.tokens.select_for_update()
                .filter(status=QueueToken.Status.WAITING)
                .order_by('token_number')
                .first()
            )
            if not next_waiting:
                return Response(
                    {
                        'detail': 'No waiting customers in this queue.',
                        'completed_token': (
                            current_serving.token_code if current_serving else None
                        ),
                        'serving_token': None,
                    },
                    status=status.HTTP_200_OK,
                )

            updated_rows = QueueToken.objects.filter(
                pk=next_waiting.pk,
                status=QueueToken.Status.WAITING,
            ).update(
                status=QueueToken.Status.SERVING,
                served_at=now,
                called_count=F('called_count') + 1,
                served_by_counter=operating_counter,
            )
            if updated_rows != 1:
                return Response(
                    {'detail': 'Token was already claimed by another request.'},
                    status=status.HTTP_409_CONFLICT,
                )

            next_waiting.refresh_from_db()
            queue.current_token_number = next_waiting.token_number
            queue.save(update_fields=['current_token_number', 'updated_at'])

            TokenHistory.objects.create(
                token=next_waiting,
                counter=operating_counter,
                actor=request.user,
                action=TokenHistory.Action.CALLED,
                from_status=QueueToken.Status.WAITING,
                to_status=QueueToken.Status.SERVING,
                note=(
                    f'Called to {operating_counter.name}'
                    if operating_counter
                    else 'Called to service'
                ),
            )
            notification_service.record_token_event(
                next_waiting,
                NotificationEvent.EventType.TOKEN_CALLED,
            )
            notification_service.check_and_notify_approaching_turns(queue)

        return Response(
            {
                'detail': f'Now serving {next_waiting.token_code}.',
                'completed_token': (
                    current_serving.token_code if current_serving else None
                ),
                'serving_token': QueueTokenSerializer(
                    next_waiting, context={'request': request}
                ).data,
            },
            status=status.HTTP_200_OK,
        )


class SkipTokenView(APIView):
    """Skip a waiting or currently serving token."""

    permission_classes = [IsAuthenticated, CanOperateQueue]

    def post(self, request, pk: int):
        token = get_object_or_404(
            QueueToken.objects.select_related(
                'queue', 'queue__organization', 'queue__counter', 'served_by_counter'
            ),
            pk=pk,
        )
        self.check_object_permissions(request, token.queue)

        with transaction.atomic():
            locked = get_object_or_404(QueueToken.objects.select_for_update(), pk=pk)
            if locked.status not in (
                QueueToken.Status.WAITING,
                QueueToken.Status.SERVING,
            ):
                return Response(
                    {
                        'detail': f'Cannot skip token {locked.token_code} because its status is {locked.status}.'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            prev_status = locked.status
            now = timezone.now()
            locked.status = QueueToken.Status.SKIPPED
            locked.skipped_at = now
            locked.save(update_fields=['status', 'skipped_at'])

            TokenHistory.objects.create(
                token=locked,
                counter=locked.served_by_counter or token.queue.counter,
                actor=request.user,
                action=TokenHistory.Action.SKIPPED,
                from_status=prev_status,
                to_status=QueueToken.Status.SKIPPED,
                note='Skipped by operator',
            )
            notification_service.record_token_event(
                locked,
                NotificationEvent.EventType.TOKEN_SKIPPED,
            )
            notification_service.check_and_notify_approaching_turns(locked.queue)

        return Response(
            {
                'detail': f'Skipped token {locked.token_code}.',
                'token': QueueTokenSerializer(locked, context={'request': request}).data,
            },
            status=status.HTTP_200_OK,
        )


class RecallTokenView(APIView):
    """Recall a previously skipped or currently serving token."""

    permission_classes = [IsAuthenticated, CanOperateQueue]

    def post(self, request, pk: int):
        token = get_object_or_404(
            QueueToken.objects.select_related(
                'queue', 'queue__organization', 'queue__counter', 'served_by_counter'
            ),
            pk=pk,
        )
        self.check_object_permissions(request, token.queue)
        operating_counter = _resolve_operating_counter(request, token.queue)

        with transaction.atomic():
            queue = get_object_or_404(
                Queue.objects.select_for_update(), pk=token.queue_id
            )
            locked = get_object_or_404(QueueToken.objects.select_for_update(), pk=pk)

            if locked.status not in (
                QueueToken.Status.SKIPPED,
                QueueToken.Status.SERVING,
            ):
                return Response(
                    {
                        'detail': f'Only SKIPPED or SERVING tokens can be recalled (current status: {locked.status}).'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if locked.status == QueueToken.Status.SKIPPED:
                other_serving = (
                    queue.tokens.filter(status=QueueToken.Status.SERVING)
                    .exclude(pk=locked.pk)
                    .first()
                )
                if other_serving is not None:
                    return Response(
                        {
                            'detail': (
                                f'Token {other_serving.token_code} is currently being served. '
                                'Complete or skip it before recalling another token.'
                            )
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            prev_status = locked.status
            now = timezone.now()
            locked.status = QueueToken.Status.SERVING
            if locked.served_at is None:
                locked.served_at = now
            locked.recalled_at = now
            locked.called_count += 1
            if operating_counter is not None:
                locked.served_by_counter = operating_counter
            locked.save(
                update_fields=[
                    'status',
                    'served_at',
                    'recalled_at',
                    'called_count',
                    'served_by_counter',
                ]
            )

            queue.current_token_number = locked.token_number
            queue.save(update_fields=['current_token_number', 'updated_at'])

            TokenHistory.objects.create(
                token=locked,
                counter=operating_counter or locked.served_by_counter,
                actor=request.user,
                action=TokenHistory.Action.RECALLED,
                from_status=prev_status,
                to_status=QueueToken.Status.SERVING,
                note=f'Recalled (call #{locked.called_count})',
            )
            notification_service.record_token_event(
                locked,
                NotificationEvent.EventType.TOKEN_RECALLED,
            )

        return Response(
            {
                'detail': f'Recalled token {locked.token_code}.',
                'token': QueueTokenSerializer(locked, context={'request': request}).data,
            },
            status=status.HTTP_200_OK,
        )


class CompleteTokenView(APIView):
    """Mark a currently serving token as completed."""

    permission_classes = [IsAuthenticated, CanOperateQueue]

    def post(self, request, pk: int):
        token = get_object_or_404(
            QueueToken.objects.select_related(
                'queue', 'queue__organization', 'queue__counter', 'served_by_counter'
            ),
            pk=pk,
        )
        self.check_object_permissions(request, token.queue)

        with transaction.atomic():
            locked = get_object_or_404(QueueToken.objects.select_for_update(), pk=pk)
            if locked.status != QueueToken.Status.SERVING:
                return Response(
                    {
                        'detail': f'Only SERVING tokens can be marked completed (current status: {locked.status}).'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            now = timezone.now()
            locked.status = QueueToken.Status.COMPLETED
            locked.completed_at = now
            locked.save(update_fields=['status', 'completed_at'])

            TokenHistory.objects.create(
                token=locked,
                counter=locked.served_by_counter or token.queue.counter,
                actor=request.user,
                action=TokenHistory.Action.COMPLETED,
                from_status=QueueToken.Status.SERVING,
                to_status=QueueToken.Status.COMPLETED,
                note='Marked completed by operator',
            )
            notification_service.record_token_event(
                locked,
                NotificationEvent.EventType.TOKEN_COMPLETED,
            )
            notification_service.check_and_notify_approaching_turns(locked.queue)

        return Response(
            {
                'detail': f'Completed token {locked.token_code}.',
                'token': QueueTokenSerializer(locked, context={'request': request}).data,
            },
            status=status.HTTP_200_OK,
        )


class TokenTrackingView(APIView):
    """Live tracking lookup scoped safely for operators or privacy-hardened public lookup."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicTrackRateThrottle]

    def get(self, request, identifier: str):
        token = None
        matched_by_tracking_uuid = False
        base_qs = QueueToken.objects.select_related(
            'queue', 'queue__organization', 'served_by_counter'
        ).prefetch_related('history__counter')

        cleaned = identifier.strip()
        if cleaned.isdigit():
            # Prevent unauthenticated sequential database ID enumeration
            if request.user and request.user.is_authenticated:
                token = base_qs.filter(pk=int(cleaned)).first()
        else:
            try:
                token = base_qs.filter(tracking_token=cleaned).first()
                if token is not None:
                    matched_by_tracking_uuid = True
            except Exception:
                token = None

            if token is None:
                queryset = base_qs.filter(token_code__iexact=cleaned)
                queue_id = request.query_params.get('queue_id')
                if queue_id and queue_id.isdigit():
                    queryset = queryset.filter(queue_id=int(queue_id))
                elif request.user and request.user.is_authenticated:
                    queryset = queryset.filter(
                        Q(queue__organization__owner=request.user)
                        | Q(
                            queue__organization__staff_members__user=request.user,
                            queue__organization__staff_members__is_active=True,
                        )
                    )
                token = queryset.order_by('-joined_at').first()

        if token is None:
            return Response(
                {'detail': f'Token "{identifier}" was not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        is_authorized_member = bool(
            request.user
            and request.user.is_authenticated
            and user_can_view_organization(request.user, token.queue.organization)
        )
        if request.user and request.user.is_authenticated and not is_authorized_member and not matched_by_tracking_uuid:
            raise PermissionDenied(
                'You do not have permission to view tokens for this organization.'
            )

        serializer_context = {
            'request': request,
            'hide_tracking_secret': not is_authorized_member and not matched_by_tracking_uuid,
        }
        return Response(
            QueueTokenSerializer(token, context=serializer_context).data
        )


# --- STEP 6: Public Customer Queue, Digital Ticket, Tracking & Display Board APIs ---


class PublicQueueDetailView(APIView):
    """Unauthenticated public queue overview looked up by unguessable public_slug."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicTrackRateThrottle]

    def get(self, request, public_slug: str):
        queue = get_object_or_404(
            Queue.objects.select_related('organization', 'counter'),
            public_slug=public_slug,
        )
        return Response(
            PublicQueueDetailSerializer(queue, context={'request': request}).data
        )


class PublicQueueJoinView(APIView):
    """Unauthenticated customer queue join returning a privacy-safe digital ticket."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicJoinRateThrottle]

    def post(self, request, public_slug: str):
        serializer = JoinQueueSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token, duplicate_prevented = _issue_queue_token(
            {'public_slug': public_slug},
            serializer.validated_data,
        )
        payload = PublicDigitalTicketSerializer(
            token, context={'request': request}
        ).data
        payload['duplicate_prevented'] = duplicate_prevented
        return Response(
            payload,
            status=(
                status.HTTP_200_OK
                if duplicate_prevented
                else status.HTTP_201_CREATED
            ),
        )


class PublicTokenTrackingView(APIView):
    """Unauthenticated live tracking by unguessable UUIDv4 tracking_token."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicTrackRateThrottle]

    def get(self, request, tracking_token):
        token = get_object_or_404(
            QueueToken.objects.select_related(
                'queue',
                'queue__organization',
                'queue__counter',
                'served_by_counter',
            ).prefetch_related('history__counter'),
            tracking_token=tracking_token,
        )
        return Response(
            PublicDigitalTicketSerializer(token, context={'request': request}).data
        )


class PublicDisplayBoardView(APIView):
    """Privacy-safe public reception display board for an organization."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicTrackRateThrottle]

    def get(self, request, org_slug: str):
        organization = get_object_or_404(Organization, slug=org_slug)
        queues_qs = (
            Queue.objects.select_related('counter', 'organization')
            .filter(organization=organization, is_active=True)
            .order_by('created_at', 'id')
        )
        queue_slug = request.query_params.get('queue')
        if queue_slug:
            queues_qs = queues_qs.filter(public_slug=queue_slug)

        queues_list = list(queues_qs)
        queue_ids = [q.id for q in queues_list]

        serving_tokens = list(
            QueueToken.objects.select_related('queue', 'served_by_counter', 'queue__counter')
            .filter(queue_id__in=queue_ids, status=QueueToken.Status.SERVING)
            .order_by('-served_at', 'token_number')
        )
        recently_called = list(
            QueueToken.objects.select_related('queue', 'served_by_counter', 'queue__counter')
            .filter(
                queue_id__in=queue_ids,
                status__in=[
                    QueueToken.Status.SERVING,
                    QueueToken.Status.COMPLETED,
                    QueueToken.Status.SKIPPED,
                ],
                served_at__isnull=False,
            )
            .order_by('-served_at', '-id')[:8]
        )

        waiting_counts_rows = (
            QueueToken.objects.filter(
                queue_id__in=queue_ids, status=QueueToken.Status.WAITING
            )
            .values('queue_id')
            .annotate(cnt=Count('id'))
        )
        waiting_by_queue = {row['queue_id']: row['cnt'] for row in waiting_counts_rows}
        serving_by_queue = {}
        for tok in serving_tokens:
            serving_by_queue.setdefault(tok.queue_id, tok.token_code)

        # Strictly omit customer names, phones, and internal DB IDs on public display boards
        def _public_display_token(tok: QueueToken) -> dict:
            counter_obj = tok.served_by_counter or tok.queue.counter
            return {
                'token_code': tok.token_code,
                'queue_name': tok.queue.name,
                'queue_public_slug': tok.queue.public_slug,
                'counter_name': counter_obj.name if counter_obj else 'Main Desk',
                'status': tok.status,
                'called_at': (tok.recalled_at or tok.served_at).isoformat()
                if (tok.recalled_at or tok.served_at)
                else None,
            }

        queues_summary = []
        for q in queues_list:
            q.annotated_waiting_count = waiting_by_queue.get(q.id, 0)
            queues_summary.append(
                {
                    'public_slug': q.public_slug,
                    'name': q.name,
                    'status': q.status,
                    'availability_status': compute_queue_availability(q),
                    'counter_name': q.counter.name if q.counter else 'All Active Counters',
                    'waiting_count': q.annotated_waiting_count,
                    'currently_serving': serving_by_queue.get(q.id),
                }
            )

        return Response(
            {
                'business': {
                    'name': organization.name,
                    'slug': organization.slug,
                    'category': organization.category,
                    'logo_url': resolve_org_logo_url(organization, request=request),
                    'is_active': organization.is_active,
                },
                'server_time': timezone.now().isoformat(),
                'currently_serving': [_public_display_token(t) for t in serving_tokens],
                'recently_called': [_public_display_token(t) for t in recently_called],
                'queues': queues_summary,
            }
        )


class NotificationStatusView(APIView):
    """Authenticated view of notification capabilities and recent org notification events."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        events_qs = NotificationEvent.objects.select_related(
            'token', 'queue', 'organization'
        ).filter(
            Q(organization__owner=request.user)
            | Q(
                organization__staff_members__user=request.user,
                organization__staff_members__is_active=True,
            )
        )
        organization_id = request.query_params.get('organization')
        if organization_id:
            if not organization_id.isdigit():
                events_qs = events_qs.none()
            else:
                org = get_object_or_404(Organization, pk=int(organization_id))
                if not user_can_view_organization(request.user, org):
                    raise PermissionDenied(
                        'You do not have permission to view notifications for this organization.'
                    )
                events_qs = events_qs.filter(organization_id=org.id)

        recent_events = events_qs.distinct()[:20]
        return Response(
            {
                'capabilities': notification_service.get_capabilities(),
                'recent_events': NotificationEventSerializer(recent_events, many=True).data,
            }
        )
