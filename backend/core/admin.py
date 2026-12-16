"""Django admin registrations for Wait Ko Bolo NO (WKBN)."""

from django.contrib import admin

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


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'full_name', 'created_at')
    search_fields = ('user__email', 'user__username', 'full_name')


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'owner',
        'category',
        'email',
        'phone',
        'is_active',
        'accepting_walkins',
        'created_at',
    )
    list_filter = ('is_active', 'accepting_walkins', 'category')
    search_fields = ('name', 'category', 'email', 'phone', 'owner__email')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(ServiceCounter)
class ServiceCounterAdmin(admin.ModelAdmin):
    list_display = ('name', 'organization', 'is_active', 'created_at')
    list_filter = ('is_active', 'organization')
    search_fields = ('name', 'organization__name')


@admin.register(StaffMember)
class StaffMemberAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'email', 'organization', 'role', 'is_active')
    list_filter = ('role', 'is_active', 'organization')
    search_fields = ('full_name', 'email', 'organization__name')


@admin.register(Queue)
class QueueAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'organization',
        'counter',
        'code_prefix',
        'status',
        'is_active',
        'max_capacity',
        'current_token_number',
        'next_token_number',
        'avg_service_minutes',
    )
    list_filter = ('status', 'is_active', 'organization')
    search_fields = ('name', 'code_prefix')


@admin.register(QueueToken)
class QueueTokenAdmin(admin.ModelAdmin):
    list_display = (
        'token_code',
        'customer_name',
        'queue',
        'status',
        'called_count',
        'joined_at',
    )
    list_filter = ('status', 'queue')
    search_fields = ('token_code', 'customer_name', 'customer_phone')


@admin.register(TokenHistory)
class TokenHistoryAdmin(admin.ModelAdmin):
    list_display = ('token', 'action', 'from_status', 'to_status', 'created_at')
    list_filter = ('action', 'to_status')
    search_fields = ('token__token_code', 'note')


@admin.register(OrganizationNotificationSettings)
class OrganizationNotificationSettingsAdmin(admin.ModelAdmin):
    list_display = (
        'organization',
        'email_enabled',
        'sms_enabled',
        'in_app_enabled',
        'approaching_turn_threshold',
        'max_retry_attempts',
        'updated_at',
    )
    list_filter = ('email_enabled', 'sms_enabled', 'in_app_enabled')
    search_fields = ('organization__name',)


@admin.register(CustomerNotificationPreference)
class CustomerNotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = (
        'token',
        'email_opt_in',
        'sms_opt_in',
        'queue_status_updates',
        'approaching_turn_alerts',
        'token_called_alerts',
        'updated_at',
    )
    list_filter = ('email_opt_in', 'sms_opt_in')
    search_fields = ('token__token_code', 'token__customer_name')


@admin.register(NotificationEvent)
class NotificationEventAdmin(admin.ModelAdmin):
    list_display = (
        'token',
        'queue',
        'event_type',
        'channel',
        'delivery_status',
        'provider_name',
        'attempt_count',
        'created_at',
    )
    list_filter = ('event_type', 'channel', 'delivery_status')
    search_fields = ('token__token_code', 'queue__name', 'detail_message', 'provider_message_id')


@admin.register(InAppNotification)
class InAppNotificationAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'recipient',
        'organization',
        'category',
        'is_read',
        'created_at',
    )
    list_filter = ('category', 'is_read', 'organization')
    search_fields = ('title', 'message', 'recipient__email')
