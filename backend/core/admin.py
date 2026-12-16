"""Django admin registrations for Wait Ko Bolo NO (WKBN)."""

from django.contrib import admin

from .models import Organization, Queue, QueueToken, UserProfile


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


@admin.register(Queue)
class QueueAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'organization',
        'code_prefix',
        'status',
        'current_token_number',
        'next_token_number',
        'avg_service_minutes',
    )
    list_filter = ('status', 'organization')
    search_fields = ('name', 'code_prefix')


@admin.register(QueueToken)
class QueueTokenAdmin(admin.ModelAdmin):
    list_display = (
        'token_code',
        'customer_name',
        'queue',
        'status',
        'joined_at',
    )
    list_filter = ('status', 'queue')
    search_fields = ('token_code', 'customer_name', 'customer_phone')
