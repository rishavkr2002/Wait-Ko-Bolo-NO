"""API views for Wait Ko Bolo NO (WKBN) foundation."""

from django.db import connection, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Organization, Queue, QueueToken
from .serializers import (
    JoinQueueSerializer,
    OrganizationSerializer,
    QueueSerializer,
    QueueTokenSerializer,
)


class HealthCheckView(APIView):
    """Health check endpoint verifying backend API and SQLite connectivity."""

    def get(self, request):
        db_status = 'ok'
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1;')
                cursor.fetchone()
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
                'version': '0.1.0',
                'database': db_status,
            },
            status=http_status,
        )


class OrganizationListCreateView(generics.ListCreateAPIView):
    """List organizations or create a new organization."""

    queryset = Organization.objects.filter(is_active=True)
    serializer_class = OrganizationSerializer


class QueueListCreateView(generics.ListCreateAPIView):
    """List virtual queues or create a new queue."""

    queryset = Queue.objects.select_related('organization').all()
    serializer_class = QueueSerializer


class QueueDetailView(generics.RetrieveAPIView):
    """Retrieve details and active tokens for a specific queue."""

    queryset = Queue.objects.select_related('organization').all()
    serializer_class = QueueSerializer

    def retrieve(self, request, *args, **kwargs):
        queue = self.get_object()
        queue_data = self.get_serializer(queue).data
        active_tokens = queue.tokens.filter(
            status__in=[QueueToken.Status.SERVING, QueueToken.Status.WAITING]
        ).order_by('token_number')
        queue_data['active_tokens'] = QueueTokenSerializer(
            active_tokens, many=True
        ).data
        return Response(queue_data)


class JoinQueueView(APIView):
    """Allow a customer to join a queue and receive an atomic sequential token."""

    def post(self, request, pk: int):
        serializer = JoinQueueSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            queue = get_object_or_404(Queue.objects.select_for_update(), pk=pk)
            if queue.status != Queue.Status.OPEN:
                return Response(
                    {
                        'detail': f'Queue "{queue.name}" is currently {queue.status.lower()} and not accepting new tokens.'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            token_number = queue.next_token_number
            token_code = queue.format_token_code(token_number)
            queue.next_token_number = token_number + 1
            queue.save(update_fields=['next_token_number'])

            token = QueueToken.objects.create(
                queue=queue,
                token_number=token_number,
                token_code=token_code,
                customer_name=serializer.validated_data['customer_name'],
                customer_phone=serializer.validated_data.get('customer_phone', ''),
            )

        return Response(
            QueueTokenSerializer(token).data,
            status=status.HTTP_201_CREATED,
        )


class CallNextTokenView(APIView):
    """Advance a queue by completing the current serving token and calling the next."""

    def post(self, request, pk: int):
        with transaction.atomic():
            queue = get_object_or_404(Queue.objects.select_for_update(), pk=pk)
            now = timezone.now()

            current_serving = (
                queue.tokens.filter(status=QueueToken.Status.SERVING)
                .order_by('token_number')
                .first()
            )
            if current_serving:
                current_serving.status = QueueToken.Status.COMPLETED
                current_serving.completed_at = now
                current_serving.save(update_fields=['status', 'completed_at'])

            next_waiting = (
                queue.tokens.filter(status=QueueToken.Status.WAITING)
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

            next_waiting.status = QueueToken.Status.SERVING
            next_waiting.served_at = now
            next_waiting.save(update_fields=['status', 'served_at'])

            queue.current_token_number = next_waiting.token_number
            queue.save(update_fields=['current_token_number'])

        return Response(
            {
                'detail': f'Now serving {next_waiting.token_code}.',
                'completed_token': (
                    current_serving.token_code if current_serving else None
                ),
                'serving_token': QueueTokenSerializer(next_waiting).data,
            },
            status=status.HTTP_200_OK,
        )


class TokenTrackingView(APIView):
    """Look up live tracking info by token ID or token code."""

    def get(self, request, identifier: str):
        token = None
        if identifier.isdigit():
            token = QueueToken.objects.select_related(
                'queue', 'queue__organization'
            ).filter(pk=int(identifier)).first()

        if token is None:
            queryset = QueueToken.objects.select_related(
                'queue', 'queue__organization'
            ).filter(token_code__iexact=identifier.strip())
            queue_id = request.query_params.get('queue_id')
            if queue_id and queue_id.isdigit():
                queryset = queryset.filter(queue_id=int(queue_id))
            token = queryset.order_by('-joined_at').first()

        if token is None:
            return Response(
                {'detail': f'Token "{identifier}" was not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(QueueTokenSerializer(token).data)
