"""API views for Wait Ko Bolo NO (WKBN) advanced queue and organization management."""

from django.db import connection, transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Organization,
    Queue,
    QueueToken,
    ServiceCounter,
    StaffMember,
    TokenHistory,
)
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
from .serializers import (
    JoinQueueSerializer,
    OrganizationSerializer,
    QueueSerializer,
    QueueTokenSerializer,
    ServiceCounterSerializer,
    StaffMemberSerializer,
)


def _accessible_org_filter(user) -> Q:
    return Q(owner=user) | Q(staff_members__user=user, staff_members__is_active=True)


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
                'version': '0.3.0',
                'database': db_status,
                'active_queues_count': active_queues_count,
                'waiting_tokens_count': waiting_tokens_count,
            },
            status=http_status,
        )


class OrganizationListCreateView(generics.ListCreateAPIView):
    """List accessible organizations or create a new owned organization."""

    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            Organization.objects.filter(_accessible_org_filter(self.request.user))
            .distinct()
            .order_by('name', 'id')
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class OrganizationDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, or delete an organization (owner to modify, staff read-only)."""

    queryset = Organization.objects.all()
    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated, IsOrganizationOwner]


class ServiceCounterListCreateView(generics.ListCreateAPIView):
    """List organization service counters or create a counter (owner only)."""

    serializer_class = ServiceCounterSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = (
            ServiceCounter.objects.select_related('organization')
            .filter(
                Q(organization__owner=self.request.user)
                | Q(
                    organization__staff_members__user=self.request.user,
                    organization__staff_members__is_active=True,
                )
            )
            .distinct()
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


class ServiceCounterDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, edit, activate/deactivate, or safely delete a service counter."""

    queryset = ServiceCounter.objects.select_related('organization').all()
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


class StaffMemberListCreateView(generics.ListCreateAPIView):
    """List or add staff members for organizations owned by the current user."""

    serializer_class = StaffMemberSerializer
    permission_classes = [IsAuthenticated]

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


class StaffMemberDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update role/counters, or remove a staff member (owner only)."""

    queryset = (
        StaffMember.objects.select_related('organization', 'user')
        .prefetch_related('counters')
        .all()
    )
    serializer_class = StaffMemberSerializer
    permission_classes = [IsAuthenticated, IsStaffOrganizationOwner]


class QueueListCreateView(generics.ListCreateAPIView):
    """List accessible queues or create a new queue (owner or manager)."""

    serializer_class = QueueSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = (
            Queue.objects.select_related('organization', 'counter')
            .filter(
                Q(organization__owner=self.request.user)
                | Q(
                    organization__staff_members__user=self.request.user,
                    organization__staff_members__is_active=True,
                )
            )
            .distinct()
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


class QueueDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, configure, or delete an organization queue."""

    queryset = Queue.objects.select_related('organization', 'counter').all()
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
            .select_related('served_by_counter')
            .prefetch_related('history__counter')
            .order_by('token_number')
        )
        skipped_tokens = (
            queue.tokens.filter(status=QueueToken.Status.SKIPPED)
            .select_related('served_by_counter')
            .prefetch_related('history__counter')
            .order_by('-skipped_at', 'token_number')
        )
        recent_completed = (
            queue.tokens.filter(status=QueueToken.Status.COMPLETED)
            .select_related('served_by_counter')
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
        queue.status = Queue.Status.PAUSED
        queue.save(update_fields=['status', 'updated_at'])
        return Response(
            QueueSerializer(queue, context={'request': request}).data,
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
        queue.status = Queue.Status.OPEN
        queue.save(update_fields=['status', 'updated_at'])
        return Response(
            QueueSerializer(queue, context={'request': request}).data,
            status=status.HTTP_200_OK,
        )


class JoinQueueView(APIView):
    """Allow a customer to join an open queue and receive an atomic sequential token."""

    permission_classes = [AllowAny]

    def post(self, request, pk: int):
        serializer = JoinQueueSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            queue = get_object_or_404(
                Queue.objects.select_related('organization').select_for_update(),
                pk=pk,
            )
            if queue.organization and (
                not queue.organization.is_active
                or not queue.organization.accepting_walkins
            ):
                return Response(
                    {
                        'detail': f'"{queue.organization.name}" is currently not accepting new queue entries.'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not queue.is_active:
                return Response(
                    {'detail': f'Queue "{queue.name}" is currently inactive.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if queue.status != Queue.Status.OPEN:
                return Response(
                    {
                        'detail': f'Queue "{queue.name}" is currently {queue.status.lower()} and not accepting new tokens.'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if queue.max_capacity is not None:
                waiting_count = queue.tokens.filter(
                    status=QueueToken.Status.WAITING
                ).count()
                if waiting_count >= queue.max_capacity:
                    return Response(
                        {
                            'detail': f'Queue "{queue.name}" has reached its maximum capacity of {queue.max_capacity}.'
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            token_number = queue.next_token_number
            token_code = queue.format_token_code(token_number)
            queue.next_token_number = token_number + 1
            queue.save(update_fields=['next_token_number', 'updated_at'])

            token = QueueToken.objects.create(
                queue=queue,
                token_number=token_number,
                token_code=token_code,
                customer_name=serializer.validated_data['customer_name'],
                customer_phone=serializer.validated_data.get('customer_phone', ''),
            )
            TokenHistory.objects.create(
                token=token,
                action=TokenHistory.Action.JOINED,
                from_status='',
                to_status=QueueToken.Status.WAITING,
                note=f'Joined queue {queue.name}',
            )

        return Response(
            QueueTokenSerializer(token, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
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

            # Guard against duplicate simultaneous claims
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

        return Response(
            {
                'detail': f'Completed token {locked.token_code}.',
                'token': QueueTokenSerializer(locked, context={'request': request}).data,
            },
            status=status.HTTP_200_OK,
        )


class TokenTrackingView(APIView):
    """Public live tracking lookup by token ID or token code."""

    permission_classes = [AllowAny]

    def get(self, request, identifier: str):
        token = None
        base_qs = QueueToken.objects.select_related(
            'queue', 'queue__organization', 'served_by_counter'
        ).prefetch_related('history__counter')

        if identifier.isdigit():
            token = base_qs.filter(pk=int(identifier)).first()

        if token is None:
            queryset = base_qs.filter(token_code__iexact=identifier.strip())
            queue_id = request.query_params.get('queue_id')
            if queue_id and queue_id.isdigit():
                queryset = queryset.filter(queue_id=int(queue_id))
            token = queryset.order_by('-joined_at').first()

        if token is None:
            return Response(
                {'detail': f'Token "{identifier}" was not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            QueueTokenSerializer(token, context={'request': request}).data
        )
