"""Django admin registrations for Wait Ko Bolo NO (WKBN)."""

from django.contrib import admin

from .models import Organization, Queue, QueueToken


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'is_active', 'created_at')
    search_fields = ('name', 'category')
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
