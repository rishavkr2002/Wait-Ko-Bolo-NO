"""Core models for Wait Ko Bolo NO (WKBN) virtual queue management."""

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
    name = models.CharField(max_length=120)
    code_prefix = models.CharField(max_length=8, default='Q')
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.OPEN,
    )
    avg_service_minutes = models.PositiveIntegerField(default=5)
    current_token_number = models.PositiveIntegerField(default=0)
    next_token_number = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def save(self, *args, **kwargs):
        self.code_prefix = (self.code_prefix or 'Q').strip().upper()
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
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        NO_SHOW = 'NO_SHOW', 'No Show'

    queue = models.ForeignKey(
        Queue,
        on_delete=models.CASCADE,
        related_name='tokens',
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
    joined_at = models.DateTimeField(auto_now_add=True)
    served_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['token_number', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['queue', 'token_number'],
                name='unique_token_number_per_queue',
            )
        ]

    def __str__(self) -> str:
        return f'{self.token_code} ({self.customer_name}) - {self.status}'
