"""Core models for Wait Ko Bolo NO (WKBN) virtual queue management."""

import secrets
import uuid

from django.conf import settings
from django.db import models
from django.utils.text import slugify

from .uploads import organization_logo_upload_path


class UserProfile(models.Model):
    """Extended profile metadata for an authenticated WKBN user."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    full_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.full_name or self.user.email or self.user.username


class Organization(models.Model):
    """Business or service organization that hosts virtual queues."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='organizations',
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    category = models.CharField(max_length=80, default='General Service')
    description = models.TextField(blank=True)
    email = models.EmailField(max_length=150, blank=True)
    phone = models.CharField(max_length=24, blank=True)
    address = models.TextField(blank=True)
    logo = models.URLField(max_length=500, blank=True)
    logo_file = models.FileField(
        upload_to=organization_logo_upload_path,
        blank=True,
        null=True,
    )
    is_active = models.BooleanField(default=True)
    accepting_walkins = models.BooleanField(default=True)
    default_avg_service_minutes = models.PositiveIntegerField(default=5)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'id']

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or 'organization'
            slug = base_slug
            counter = 1
            while Organization.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f'{base_slug}-{counter}'
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class ServiceCounter(models.Model):
    """A physical or virtual service counter owned by an organization."""

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='counters',
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'id']

    def __str__(self) -> str:
        return f'{self.organization.name} - {self.name}'


class StaffMember(models.Model):
    """Staff member belonging to an organization and assigned to counters."""

    class Role(models.TextChoices):
        MANAGER = 'MANAGER', 'Queue Manager'
        COUNTER_STAFF = 'COUNTER_STAFF', 'Counter Staff'

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='staff_members',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='staff_assignments',
        null=True,
        blank=True,
    )
    full_name = models.CharField(max_length=150)
    email = models.EmailField(max_length=150)
    role = models.CharField(
        max_length=24,
        choices=Role.choices,
        default=Role.COUNTER_STAFF,
    )
    counters = models.ManyToManyField(
        ServiceCounter,
        related_name='assigned_staff',
        blank=True,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['full_name', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['organization', 'email'],
                name='unique_staff_email_per_org',
            )
        ]

    def save(self, *args, **kwargs):
        self.email = (self.email or '').strip().lower()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f'{self.full_name} ({self.organization.name})'


class Queue(models.Model):
    """A virtual service queue managed by an organization."""

    class Status(models.TextChoices):
        OPEN = 'OPEN', 'Open'
        PAUSED = 'PAUSED', 'Paused'
        CLOSED = 'CLOSED', 'Closed'

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='queues',
        null=True,
        blank=True,
    )
    counter = models.ForeignKey(
        ServiceCounter,
        on_delete=models.SET_NULL,
        related_name='queues',
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=120)
    public_slug = models.SlugField(max_length=160, unique=True, blank=True)
    code_prefix = models.CharField(max_length=8, default='Q')
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.OPEN,
    )
    is_active = models.BooleanField(default=True)
    max_capacity = models.PositiveIntegerField(null=True, blank=True)
    avg_service_minutes = models.PositiveIntegerField(default=5)
    current_token_number = models.PositiveIntegerField(default=0)
    next_token_number = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at', 'id']
        indexes = [
            models.Index(
                fields=['organization', 'is_active', 'status'],
                name='idx_queue_org_active_stat',
            ),
        ]

    def save(self, *args, **kwargs):
        self.code_prefix = (self.code_prefix or 'Q').strip().upper()
        if not self.public_slug:
            base = slugify(self.name) or 'queue'
            candidate = f'{base[:130]}-{secrets.token_hex(3)}'
            while Queue.objects.filter(public_slug=candidate).exclude(pk=self.pk).exists():
                candidate = f'{base[:130]}-{secrets.token_hex(3)}'
            self.public_slug = candidate
        super().save(*args, **kwargs)

    def format_token_code(self, number: int) -> str:
        return f'{self.code_prefix}-{number:03d}'

    def __str__(self) -> str:
        org_name = self.organization.name if self.organization else 'WKBN'
        return f'{org_name} - {self.name} ({self.code_prefix})'


class QueueToken(models.Model):
    """An individual customer token issued for a virtual queue."""

    class Status(models.TextChoices):
        WAITING = 'WAITING', 'Waiting'
        SERVING = 'SERVING', 'Serving'
        SKIPPED = 'SKIPPED', 'Skipped'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        NO_SHOW = 'NO_SHOW', 'No Show'

    queue = models.ForeignKey(
        Queue,
        on_delete=models.CASCADE,
        related_name='tokens',
    )
    served_by_counter = models.ForeignKey(
        ServiceCounter,
        on_delete=models.SET_NULL,
        related_name='served_tokens',
        null=True,
        blank=True,
    )
    tracking_token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
    )
    client_request_id = models.CharField(
        max_length=64,
        null=True,
        blank=True,
    )
    token_number = models.PositiveIntegerField()
    token_code = models.CharField(max_length=24, db_index=True)
    customer_name = models.CharField(max_length=120)
    customer_phone = models.CharField(max_length=24, blank=True)
    customer_email = models.EmailField(max_length=150, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.WAITING,
    )
    called_count = models.PositiveIntegerField(default=0)
    joined_at = models.DateTimeField(auto_now_add=True)
    served_at = models.DateTimeField(null=True, blank=True)
    skipped_at = models.DateTimeField(null=True, blank=True)
    recalled_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['token_number', 'id']
        indexes = [
            models.Index(
                fields=['queue', 'status', 'token_number'],
                name='idx_tok_q_stat_num',
            ),
            models.Index(
                fields=['queue', 'joined_at'],
                name='idx_tok_q_joined',
            ),
            models.Index(
                fields=['status', 'joined_at'],
                name='idx_tok_stat_joined',
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['queue', 'token_number'],
                name='unique_token_number_per_queue',
            ),
            models.UniqueConstraint(
                fields=['queue', 'client_request_id'],
                condition=models.Q(client_request_id__isnull=False),
                name='unique_client_request_per_queue',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.token_code} ({self.customer_name}) - {self.status}'


class TokenHistory(models.Model):
    """Audit log of every status transition for a queue token."""

    class Action(models.TextChoices):
        JOINED = 'JOINED', 'Joined Queue'
        CALLED = 'CALLED', 'Called to Counter'
        SKIPPED = 'SKIPPED', 'Skipped'
        RECALLED = 'RECALLED', 'Recalled'
        COMPLETED = 'COMPLETED', 'Completed'

    token = models.ForeignKey(
        QueueToken,
        on_delete=models.CASCADE,
        related_name='history',
    )
    counter = models.ForeignKey(
        ServiceCounter,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    action = models.CharField(max_length=24, choices=Action.choices)
    from_status = models.CharField(max_length=16, blank=True)
    to_status = models.CharField(max_length=16)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        indexes = [
            models.Index(
                fields=['token', 'created_at'],
                name='idx_hist_tok_created',
            ),
            models.Index(
                fields=['action', 'created_at'],
                name='idx_hist_act_created',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.token.token_code}: {self.action} ({self.from_status} -> {self.to_status})'


def default_enabled_notification_events() -> dict:
    """Default channel-to-event mapping for newly initialized organizations."""
    return {
        'EMAIL': [
            'QUEUE_JOINED',
            'APPROACHING_TURN',
            'TOKEN_CALLED',
            'SERVICE_COMPLETED',
        ],
        'SMS': [
            'APPROACHING_TURN',
            'TOKEN_CALLED',
        ],
        'IN_APP': [
            'QUEUE_JOINED',
            'APPROACHING_TURN',
            'TOKEN_CALLED',
            'SERVICE_STARTED',
            'SERVICE_COMPLETED',
            'TOKEN_SKIPPED',
            'QUEUE_PAUSED',
            'QUEUE_RESUMED',
        ],
    }


class OrganizationNotificationSettings(models.Model):
    """Organization-level notification channel and retry configuration."""

    organization = models.OneToOneField(
        Organization,
        on_delete=models.CASCADE,
        related_name='notification_settings',
    )
    email_enabled = models.BooleanField(default=True)
    sms_enabled = models.BooleanField(default=True)
    in_app_enabled = models.BooleanField(default=True)
    enabled_events = models.JSONField(default=default_enabled_notification_events)
    approaching_turn_threshold = models.PositiveIntegerField(default=2)
    max_retry_attempts = models.PositiveIntegerField(default=3)
    retry_backoff_seconds = models.PositiveIntegerField(default=60)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f'Notification Settings ({self.organization.name})'


class CustomerNotificationPreference(models.Model):
    """Customer consent and notification preferences linked to a queue token."""

    token = models.OneToOneField(
        QueueToken,
        on_delete=models.CASCADE,
        related_name='notification_preference',
    )
    email_opt_in = models.BooleanField(default=False)
    sms_opt_in = models.BooleanField(default=False)
    queue_status_updates = models.BooleanField(default=True)
    approaching_turn_alerts = models.BooleanField(default=True)
    token_called_alerts = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f'Preferences for {self.token.token_code}'


class NotificationEvent(models.Model):
    """Audit record of customer notification triggers, retries, and delivery status."""

    class EventType(models.TextChoices):
        QUEUE_JOINED = 'QUEUE_JOINED', 'Queue Joined'
        APPROACHING_TURN = 'APPROACHING_TURN', 'Approaching Turn'
        TOKEN_CALLED = 'TOKEN_CALLED', 'Token Called'
        SERVICE_STARTED = 'SERVICE_STARTED', 'Service Started'
        SERVICE_COMPLETED = 'SERVICE_COMPLETED', 'Service Completed'
        TOKEN_COMPLETED = 'TOKEN_COMPLETED', 'Token Completed'
        TOKEN_SKIPPED = 'TOKEN_SKIPPED', 'Token Skipped'
        TOKEN_RECALLED = 'TOKEN_RECALLED', 'Token Recalled'
        QUEUE_PAUSED = 'QUEUE_PAUSED', 'Queue Paused'
        QUEUE_RESUMED = 'QUEUE_RESUMED', 'Queue Resumed'

    class Channel(models.TextChoices):
        NONE = 'NONE', 'None Configured'
        EMAIL = 'EMAIL', 'Email'
        SMS = 'SMS', 'SMS'
        IN_APP = 'IN_APP', 'In-App'

    class DeliveryStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PROCESSING = 'PROCESSING', 'Processing'
        SENT = 'SENT', 'Sent'
        DELIVERED = 'DELIVERED', 'Delivered'
        FAILED = 'FAILED', 'Failed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        NOT_CONFIGURED = 'NOT_CONFIGURED', 'Provider Not Configured'

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='notification_events',
        null=True,
        blank=True,
    )
    queue = models.ForeignKey(
        Queue,
        on_delete=models.CASCADE,
        related_name='notification_events',
    )
    token = models.ForeignKey(
        QueueToken,
        on_delete=models.CASCADE,
        related_name='notification_events',
        null=True,
        blank=True,
    )
    event_type = models.CharField(max_length=32, choices=EventType.choices)
    channel = models.CharField(
        max_length=16,
        choices=Channel.choices,
        default=Channel.NONE,
    )
    delivery_status = models.CharField(
        max_length=24,
        choices=DeliveryStatus.choices,
        default=DeliveryStatus.PENDING,
    )
    dedup_key = models.CharField(max_length=160, null=True, blank=True)
    provider_name = models.CharField(max_length=64, default='none')
    provider_message_id = models.CharField(max_length=128, blank=True)
    subject = models.CharField(max_length=160, blank=True)
    message_preview = models.CharField(max_length=255, blank=True)
    detail_message = models.CharField(max_length=255, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    attempt_count = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveIntegerField(default=3)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    processing_started_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(
                fields=['organization', 'delivery_status', 'created_at'],
                name='idx_notif_org_stat_dt',
            ),
            models.Index(
                fields=['delivery_status', 'next_retry_at'],
                name='idx_notif_stat_retry',
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['dedup_key'],
                condition=models.Q(dedup_key__isnull=False),
                name='unique_notification_dedup_key',
            )
        ]

    def __str__(self) -> str:
        code = self.token.token_code if self.token else self.queue.name
        return f'{code} - {self.event_type} ({self.channel}: {self.delivery_status})'


class InAppNotification(models.Model):
    """In-app notification delivered to an authenticated organization user."""

    class Category(models.TextChoices):
        QUEUE_EVENT = 'QUEUE_EVENT', 'Queue Event'
        TOKEN_EVENT = 'TOKEN_EVENT', 'Token Event'
        DELIVERY_ALERT = 'DELIVERY_ALERT', 'Delivery Alert'

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='in_app_notifications',
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='in_app_notifications',
    )
    queue = models.ForeignKey(
        Queue,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    token = models.ForeignKey(
        QueueToken,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    event = models.ForeignKey(
        NotificationEvent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='in_app_items',
    )
    category = models.CharField(
        max_length=32,
        choices=Category.choices,
        default=Category.TOKEN_EVENT,
    )
    title = models.CharField(max_length=140)
    message = models.CharField(max_length=255)
    action_tab = models.CharField(max_length=32, default='queues')
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(
                fields=['recipient', 'organization', 'is_read', 'created_at'],
                name='idx_inapp_rec_org_read',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.recipient_id}: {self.title}'
