"""Core models for Wait Ko Bolo NO (WKBN) virtual queue management."""

import secrets
import uuid

from django.conf import settings
from django.db import models
from django.utils.text import slugify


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
        upload_to='organization_logos/',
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

    def __str__(self) -> str:
        return f'{self.token.token_code}: {self.action} ({self.from_status} -> {self.to_status})'


class NotificationEvent(models.Model):
    """Audit record of customer notification triggers and delivery capability."""

    class EventType(models.TextChoices):
        TOKEN_CALLED = 'TOKEN_CALLED', 'Token Called'
        TOKEN_SKIPPED = 'TOKEN_SKIPPED', 'Token Skipped'
        TOKEN_RECALLED = 'TOKEN_RECALLED', 'Token Recalled'
        TOKEN_COMPLETED = 'TOKEN_COMPLETED', 'Token Completed'

    class Channel(models.TextChoices):
        NONE = 'NONE', 'None Configured'
        EMAIL = 'EMAIL', 'Email'
        SMS = 'SMS', 'SMS'

    class DeliveryStatus(models.TextChoices):
        NOT_CONFIGURED = 'NOT_CONFIGURED', 'Provider Not Configured'
        SENT = 'SENT', 'Sent'
        FAILED = 'FAILED', 'Failed'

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
        default=DeliveryStatus.NOT_CONFIGURED,
    )
    provider_name = models.CharField(max_length=64, default='none')
    detail_message = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self) -> str:
        return f'{self.token.token_code} - {self.event_type} ({self.delivery_status})'
