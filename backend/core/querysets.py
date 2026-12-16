"""Optimized, N+1-free queryset annotators shared across API views and auth payloads."""

from __future__ import annotations

from django.db.models import Count, OuterRef, Prefetch, Subquery, Value
from django.db.models.functions import Coalesce

from .models import Queue, QueueToken, ServiceCounter, StaffMember


def annotate_organization_queryset(queryset):
    """Annotate organization metrics and prefetch active staff/counters in constant queries."""
    queue_count_sq = (
        Queue.objects.filter(organization=OuterRef('pk'))
        .order_by()
        .values('organization')
        .annotate(cnt=Count('id'))
        .values('cnt')[:1]
    )
    counter_count_sq = (
        ServiceCounter.objects.filter(organization=OuterRef('pk'))
        .order_by()
        .values('organization')
        .annotate(cnt=Count('id'))
        .values('cnt')[:1]
    )
    waiting_count_sq = (
        QueueToken.objects.filter(
            queue__organization=OuterRef('pk'),
            status=QueueToken.Status.WAITING,
        )
        .order_by()
        .values('queue__organization')
        .annotate(cnt=Count('id'))
        .values('cnt')[:1]
    )
    active_staff_prefetch = Prefetch(
        'staff_members',
        queryset=StaffMember.objects.filter(is_active=True).prefetch_related('counters'),
    )
    return queryset.prefetch_related(active_staff_prefetch).annotate(
        annotated_queue_count=Coalesce(Subquery(queue_count_sq), Value(0)),
        annotated_counter_count=Coalesce(Subquery(counter_count_sq), Value(0)),
        annotated_waiting_count=Coalesce(Subquery(waiting_count_sq), Value(0)),
    )


def annotate_counter_queryset(queryset):
    """Annotate service counter metrics cleanly without N+1 queries."""
    queue_count_sq = (
        Queue.objects.filter(counter=OuterRef('pk'))
        .order_by()
        .values('counter')
        .annotate(cnt=Count('id'))
        .values('cnt')[:1]
    )
    active_tokens_sq = (
        QueueToken.objects.filter(
            queue__counter=OuterRef('pk'),
            status__in=[QueueToken.Status.WAITING, QueueToken.Status.SERVING],
        )
        .order_by()
        .values('queue__counter')
        .annotate(cnt=Count('id'))
        .values('cnt')[:1]
    )
    assigned_staff_sq = (
        StaffMember.counters.through.objects.filter(
            servicecounter_id=OuterRef('pk'),
            staffmember__is_active=True,
        )
        .order_by()
        .values('servicecounter_id')
        .annotate(cnt=Count('staffmember_id'))
        .values('cnt')[:1]
    )
    return queryset.select_related('organization').annotate(
        annotated_queue_count=Coalesce(Subquery(queue_count_sq), Value(0)),
        annotated_active_tokens_count=Coalesce(Subquery(active_tokens_sq), Value(0)),
        annotated_assigned_staff_count=Coalesce(Subquery(assigned_staff_sq), Value(0)),
    )


def _token_status_count_subquery(status_value: str):
    return Coalesce(
        Subquery(
            QueueToken.objects.filter(queue=OuterRef('pk'), status=status_value)
            .order_by()
            .values('queue')
            .annotate(cnt=Count('id'))
            .values('cnt')[:1]
        ),
        Value(0),
    )


def annotate_queue_queryset(queryset):
    """Annotate queue token counts, currently serving token, and active counter count."""
    org_counters_sq = Coalesce(
        Subquery(
            ServiceCounter.objects.filter(
                organization=OuterRef('organization_id'),
                is_active=True,
            )
            .order_by()
            .values('organization')
            .annotate(cnt=Count('id'))
            .values('cnt')[:1]
        ),
        Value(0),
    )
    serving_code_sq = Subquery(
        QueueToken.objects.filter(
            queue=OuterRef('pk'),
            status=QueueToken.Status.SERVING,
        )
        .order_by('-served_at', '-token_number')
        .values('token_code')[:1]
    )
    return queryset.select_related('organization', 'counter').annotate(
        annotated_waiting_count=_token_status_count_subquery(QueueToken.Status.WAITING),
        annotated_serving_count=_token_status_count_subquery(QueueToken.Status.SERVING),
        annotated_skipped_count=_token_status_count_subquery(QueueToken.Status.SKIPPED),
        annotated_completed_count=_token_status_count_subquery(
            QueueToken.Status.COMPLETED
        ),
        annotated_org_active_counters_count=org_counters_sq,
        annotated_currently_serving=serving_code_sq,
    )
