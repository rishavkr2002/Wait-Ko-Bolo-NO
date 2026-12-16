"""DRF serializers for Wait Ko Bolo NO (WKBN) API."""

from rest_framework import serializers

from .models import Organization, Queue, QueueToken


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
    """Serializer for business/service organizations."""

    owner_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Organization
        fields = [
            'id',
            'owner_id',
            'name',
            'slug',
            'category',
            'description',
            'is_active',
            'created_at',
        ]
        read_only_fields = ['id', 'owner_id', 'slug', 'created_at']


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
