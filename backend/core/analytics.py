"""Database-aggregated analytics, peak-hour analysis, and export builders for WKBN."""

import csv
import io
from datetime import date, datetime, time, timedelta

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Max, Q
from django.db.models.functions import (
    ExtractHour,
    ExtractWeekDay,
    TruncDate,
    TruncMonth,
    TruncWeek,
)
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import (
    Organization,
    Queue,
    QueueToken,
    ServiceCounter,
    StaffMember,
    TokenHistory,
)
from .pdf_export import build_analytics_pdf

VALID_PRESETS = {
    'today',
    'yesterday',
    'last_7_days',
    'last_30_days',
    'this_month',
    'custom',
}

WEEKDAY_LABELS = {
    1: 'Sun',
    2: 'Mon',
    3: 'Tue',
    4: 'Wed',
    5: 'Thu',
    6: 'Fri',
    7: 'Sat',
}


def _duration_to_minutes(delta: timedelta | None) -> float | None:
    if delta is None:
        return None
    seconds = delta.total_seconds()
    if seconds < 0:
        return 0.0
    return round(seconds / 60.0, 2)


def resolve_date_range(params) -> dict:
    """Validate and resolve timezone-aware start/end datetimes from query params."""
    preset = (params.get('preset') or 'last_7_days').strip().lower()
    if preset not in VALID_PRESETS:
        raise ValidationError(
            {
                'preset': (
                    f'Invalid preset "{preset}". Expected one of: '
                    + ', '.join(sorted(VALID_PRESETS))
                )
            }
        )

    tz = timezone.get_current_timezone()
    today = timezone.localdate()

    if preset == 'today':
        start_date = today
        end_date = today
    elif preset == 'yesterday':
        start_date = today - timedelta(days=1)
        end_date = start_date
    elif preset == 'last_7_days':
        start_date = today - timedelta(days=6)
        end_date = today
    elif preset == 'last_30_days':
        start_date = today - timedelta(days=29)
        end_date = today
    elif preset == 'this_month':
        start_date = today.replace(day=1)
        end_date = today
    else:
        raw_start = (params.get('start_date') or '').strip()
        raw_end = (params.get('end_date') or '').strip()
        if not raw_start or not raw_end:
            raise ValidationError(
                {'date_range': 'Both start_date and end_date (YYYY-MM-DD) are required for custom range.'}
            )
        try:
            start_date = date.fromisoformat(raw_start)
            end_date = date.fromisoformat(raw_end)
        except ValueError:
            raise ValidationError(
                {'date_range': 'Invalid date format. Expected YYYY-MM-DD.'}
            )
        if start_date > end_date:
            raise ValidationError(
                {'date_range': 'start_date cannot be after end_date.'}
            )
        if (end_date - start_date).days > 366:
            raise ValidationError(
                {'date_range': 'Custom date range cannot exceed 366 days.'}
            )

    start_dt = timezone.make_aware(datetime.combine(start_date, time.min), tz)
    end_dt = timezone.make_aware(datetime.combine(end_date, time.max), tz)

    return {
        'preset': preset,
        'start_date': start_date.isoformat(),
        'end_date': end_date.isoformat(),
        'start_dt': start_dt,
        'end_dt': end_dt,
        'timezone': str(tz),
    }


def _token_status_aggregates() -> dict:
    return {
        'total': Count('id'),
        'waiting': Count('id', filter=Q(status=QueueToken.Status.WAITING)),
        'serving': Count('id', filter=Q(status=QueueToken.Status.SERVING)),
        'completed': Count('id', filter=Q(status=QueueToken.Status.COMPLETED)),
        'skipped': Count('id', filter=Q(status=QueueToken.Status.SKIPPED)),
        'cancelled': Count(
            'id',
            filter=Q(status__in=[QueueToken.Status.CANCELLED, QueueToken.Status.NO_SHOW]),
        ),
    }


def get_overview_analytics(org: Organization, date_range: dict) -> dict:
    """Return live org counts + period-filtered KPIs via ORM aggregation."""
    start_dt = date_range['start_dt']
    end_dt = date_range['end_dt']

    live_tokens = QueueToken.objects.filter(queue__organization=org)
    live_counts = live_tokens.aggregate(
        waiting_now=Count('id', filter=Q(status=QueueToken.Status.WAITING)),
        serving_now=Count('id', filter=Q(status=QueueToken.Status.SERVING)),
    )
    queue_counts = org.queues.aggregate(
        total_queues=Count('id'),
        active_queues=Count('id', filter=Q(is_active=True, status=Queue.Status.OPEN)),
    )
    counter_counts = org.counters.aggregate(
        total_counters=Count('id'),
        active_counters=Count('id', filter=Q(is_active=True)),
    )

    period_tokens = live_tokens.filter(joined_at__range=(start_dt, end_dt))
    wait_expr = ExpressionWrapper(
        F('served_at') - F('joined_at'), output_field=DurationField()
    )
    service_expr = ExpressionWrapper(
        F('completed_at') - F('served_at'), output_field=DurationField()
    )

    period_agg = period_tokens.aggregate(
        total_tokens=Count('id'),
        waiting_tokens=Count('id', filter=Q(status=QueueToken.Status.WAITING)),
        serving_tokens=Count('id', filter=Q(status=QueueToken.Status.SERVING)),
        completed_tokens=Count('id', filter=Q(status=QueueToken.Status.COMPLETED)),
        skipped_tokens=Count('id', filter=Q(status=QueueToken.Status.SKIPPED)),
        cancelled_tokens=Count(
            'id',
            filter=Q(status__in=[QueueToken.Status.CANCELLED, QueueToken.Status.NO_SHOW]),
        ),
        avg_wait=Avg(wait_expr, filter=Q(served_at__isnull=False)),
        max_wait=Max(wait_expr, filter=Q(served_at__isnull=False)),
        wait_samples=Count('id', filter=Q(served_at__isnull=False)),
        avg_service=Avg(
            service_expr,
            filter=Q(served_at__isnull=False, completed_at__isnull=False),
        ),
        service_samples=Count(
            'id',
            filter=Q(served_at__isnull=False, completed_at__isnull=False),
        ),
    )

    total = period_agg['total_tokens'] or 0
    completed = period_agg['completed_tokens'] or 0
    completion_rate = round((completed / total) * 100.0, 1) if total > 0 else 0.0

    return {
        'organization': {
            'id': org.id,
            'name': org.name,
            'category': org.category,
        },
        'date_range': {
            'preset': date_range['preset'],
            'start_date': date_range['start_date'],
            'end_date': date_range['end_date'],
            'timezone': date_range['timezone'],
        },
        'live_snapshot': {
            'waiting_now': live_counts['waiting_now'] or 0,
            'serving_now': live_counts['serving_now'] or 0,
            'active_queues': queue_counts['active_queues'] or 0,
            'total_queues': queue_counts['total_queues'] or 0,
            'active_counters': counter_counts['active_counters'] or 0,
            'total_counters': counter_counts['total_counters'] or 0,
        },
        'period_summary': {
            'total_tokens': total,
            'waiting_tokens': period_agg['waiting_tokens'] or 0,
            'serving_tokens': period_agg['serving_tokens'] or 0,
            'completed_tokens': completed,
            'skipped_tokens': period_agg['skipped_tokens'] or 0,
            'cancelled_tokens': period_agg['cancelled_tokens'] or 0,
            'completion_rate_percent': completion_rate,
            'average_waiting_minutes': _duration_to_minutes(period_agg['avg_wait']),
            'max_waiting_minutes': _duration_to_minutes(period_agg['max_wait']),
            'waiting_sample_count': period_agg['wait_samples'] or 0,
            'average_service_minutes': _duration_to_minutes(period_agg['avg_service']),
            'service_sample_count': period_agg['service_samples'] or 0,
        },
    }


def _serialize_trend_rows(queryset, trunc_expr) -> list[dict]:
    rows = (
        queryset.annotate(period=trunc_expr)
        .values('period')
        .annotate(**_token_status_aggregates())
        .order_by('period')
    )
    results = []
    for row in rows:
        period_val = row['period']
        period_str = (
            period_val.date().isoformat()
            if isinstance(period_val, datetime)
            else period_val.isoformat()
        )
        results.append(
            {
                'period': period_str,
                'total': row['total'],
                'completed': row['completed'],
                'skipped': row['skipped'],
                'waiting': row['waiting'],
                'serving': row['serving'],
                'cancelled': row['cancelled'],
            }
        )
    return results


def get_trends_and_peaks(org: Organization, date_range: dict) -> dict:
    """Return daily/weekly/monthly trends plus peak-hour & weekday analytics."""
    start_dt = date_range['start_dt']
    end_dt = date_range['end_dt']
    tz = timezone.get_current_timezone()

    period_tokens = QueueToken.objects.filter(
        queue__organization=org,
        joined_at__range=(start_dt, end_dt),
    )

    daily = _serialize_trend_rows(period_tokens, TruncDate('joined_at', tzinfo=tz))
    weekly = _serialize_trend_rows(period_tokens, TruncWeek('joined_at', tzinfo=tz))
    monthly = _serialize_trend_rows(period_tokens, TruncMonth('joined_at', tzinfo=tz))

    # Peak hours (only observed hours, mapped honestly)
    hourly_rows = (
        period_tokens.annotate(hour=ExtractHour('joined_at', tzinfo=tz))
        .values('hour')
        .annotate(total=Count('id'))
        .order_by('hour')
    )
    hourly_distribution = [
        {
            'hour': row['hour'],
            'label': f"{row['hour']:02d}:00",
            'total': row['total'],
        }
        for row in hourly_rows
    ]

    weekday_rows = (
        period_tokens.annotate(weekday=ExtractWeekDay('joined_at', tzinfo=tz))
        .values('weekday')
        .annotate(total=Count('id'))
        .order_by('weekday')
    )
    weekday_distribution = [
        {
            'weekday': row['weekday'],
            'label': WEEKDAY_LABELS.get(row['weekday'], str(row['weekday'])),
            'total': row['total'],
        }
        for row in weekday_rows
    ]

    heatmap_rows = (
        period_tokens.annotate(
            weekday=ExtractWeekDay('joined_at', tzinfo=tz),
            hour=ExtractHour('joined_at', tzinfo=tz),
        )
        .values('weekday', 'hour')
        .annotate(total=Count('id'))
        .order_by('weekday', 'hour')
    )
    arrival_heatmap = [
        {
            'weekday': row['weekday'],
            'weekday_label': WEEKDAY_LABELS.get(row['weekday'], str(row['weekday'])),
            'hour': row['hour'],
            'hour_label': f"{row['hour']:02d}:00",
            'total': row['total'],
        }
        for row in heatmap_rows
    ]

    if hourly_distribution:
        max_h = max(r['total'] for r in hourly_distribution)
        min_h = min(r['total'] for r in hourly_distribution)
        busiest_hours = [r for r in hourly_distribution if r['total'] == max_h]
        quiet_hours = [r for r in hourly_distribution if r['total'] == min_h]
    else:
        busiest_hours = []
        quiet_hours = []

    if weekday_distribution:
        max_d = max(r['total'] for r in weekday_distribution)
        min_d = min(r['total'] for r in weekday_distribution)
        busiest_days = [r for r in weekday_distribution if r['total'] == max_d]
        quiet_days = [r for r in weekday_distribution if r['total'] == min_d]
    else:
        busiest_days = []
        quiet_days = []

    return {
        'daily': daily,
        'weekly': weekly,
        'monthly': monthly,
        'hourly_distribution': hourly_distribution,
        'weekday_distribution': weekday_distribution,
        'arrival_heatmap': arrival_heatmap,
        'busiest_hours': busiest_hours,
        'quiet_hours': quiet_hours,
        'busiest_days': busiest_days,
        'quiet_days': quiet_days,
    }


def get_counter_performance(org: Organization, date_range: dict) -> dict:
    """Return counter-level analytics and trends for an organization."""
    start_dt = date_range['start_dt']
    end_dt = date_range['end_dt']
    tz = timezone.get_current_timezone()

    wait_expr = ExpressionWrapper(
        F('served_tokens__served_at') - F('served_tokens__joined_at'),
        output_field=DurationField(),
    )
    service_expr = ExpressionWrapper(
        F('served_tokens__completed_at') - F('served_tokens__served_at'),
        output_field=DurationField(),
    )
    in_range = Q(served_tokens__joined_at__range=(start_dt, end_dt))

    counters_qs = (
        ServiceCounter.objects.filter(organization=org)
        .annotate(
            tokens_handled=Count('served_tokens', filter=in_range, distinct=True),
            completed_tokens=Count(
                'served_tokens',
                filter=in_range & Q(served_tokens__status=QueueToken.Status.COMPLETED),
                distinct=True,
            ),
            skipped_tokens=Count(
                'served_tokens',
                filter=in_range & Q(served_tokens__status=QueueToken.Status.SKIPPED),
                distinct=True,
            ),
            avg_wait=Avg(
                wait_expr,
                filter=in_range & Q(served_tokens__served_at__isnull=False),
            ),
            avg_service=Avg(
                service_expr,
                filter=in_range
                & Q(
                    served_tokens__served_at__isnull=False,
                    served_tokens__completed_at__isnull=False,
                ),
            ),
        )
        .order_by('name', 'id')
    )

    # Live current workload per counter (waiting on linked queues + currently serving on counter)
    live_waiting_by_counter = dict(
        QueueToken.objects.filter(
            queue__organization=org,
            queue__counter__isnull=False,
            status=QueueToken.Status.WAITING,
        )
        .values('queue__counter_id')
        .annotate(c=Count('id'))
        .values_list('queue__counter_id', 'c')
    )
    live_serving_by_counter = dict(
        QueueToken.objects.filter(
            queue__organization=org,
            served_by_counter__isnull=False,
            status=QueueToken.Status.SERVING,
        )
        .values('served_by_counter_id')
        .annotate(c=Count('id'))
        .values_list('served_by_counter_id', 'c')
    )

    counters_data = []
    for counter in counters_qs:
        current_workload = (
            live_waiting_by_counter.get(counter.id, 0)
            + live_serving_by_counter.get(counter.id, 0)
        )
        counters_data.append(
            {
                'counter_id': counter.id,
                'name': counter.name,
                'is_active': counter.is_active,
                'tokens_handled': counter.tokens_handled or 0,
                'completed_tokens': counter.completed_tokens or 0,
                'skipped_tokens': counter.skipped_tokens or 0,
                'average_waiting_minutes': _duration_to_minutes(counter.avg_wait),
                'average_service_minutes': _duration_to_minutes(counter.avg_service),
                'current_workload': current_workload,
            }
        )

    trend_rows = (
        QueueToken.objects.filter(
            queue__organization=org,
            served_by_counter__isnull=False,
            joined_at__range=(start_dt, end_dt),
        )
        .annotate(period=TruncDate('joined_at', tzinfo=tz))
        .values('period', 'served_by_counter_id', 'served_by_counter__name')
        .annotate(
            handled=Count('id'),
            completed=Count('id', filter=Q(status=QueueToken.Status.COMPLETED)),
            skipped=Count('id', filter=Q(status=QueueToken.Status.SKIPPED)),
        )
        .order_by('period', 'served_by_counter__name')
    )
    counter_trends = [
        {
            'period': (
                r['period'].date().isoformat()
                if isinstance(r['period'], datetime)
                else r['period'].isoformat()
            ),
            'counter_id': r['served_by_counter_id'],
            'counter_name': r['served_by_counter__name'],
            'handled': r['handled'],
            'completed': r['completed'],
            'skipped': r['skipped'],
        }
        for r in trend_rows
    ]

    return {
        'counters': counters_data,
        'trends': counter_trends,
    }


def get_staff_performance(org: Organization, date_range: dict) -> dict:
    """Return staff analytics strictly attributed via TokenHistory.actor."""
    start_dt = date_range['start_dt']
    end_dt = date_range['end_dt']

    staff_list = list(
        StaffMember.objects.filter(organization=org)
        .select_related('user')
        .order_by('full_name', 'id')
    )
    user_ids = [s.user_id for s in staff_list if s.user_id is not None]

    handled_actions = [
        TokenHistory.Action.CALLED,
        TokenHistory.Action.RECALLED,
        TokenHistory.Action.SKIPPED,
        TokenHistory.Action.COMPLETED,
    ]
    period_history = TokenHistory.objects.filter(
        token__queue__organization=org,
        created_at__range=(start_dt, end_dt),
    )

    stats_by_actor: dict[int, dict] = {}
    if user_ids:
        agg_rows = (
            period_history.filter(actor_id__in=user_ids)
            .values('actor_id')
            .annotate(
                tokens_handled=Count(
                    'token_id',
                    filter=Q(action__in=handled_actions),
                    distinct=True,
                ),
                completed_tokens=Count(
                    'token_id',
                    filter=Q(action=TokenHistory.Action.COMPLETED),
                    distinct=True,
                ),
                skipped_tokens=Count(
                    'token_id',
                    filter=Q(action=TokenHistory.Action.SKIPPED),
                    distinct=True,
                ),
            )
        )
        for row in agg_rows:
            stats_by_actor[row['actor_id']] = {
                'tokens_handled': row['tokens_handled'] or 0,
                'completed_tokens': row['completed_tokens'] or 0,
                'skipped_tokens': row['skipped_tokens'] or 0,
                'average_service_minutes': None,
            }

        # Average service duration per staff member across tokens they completed
        service_expr = ExpressionWrapper(
            F('token__completed_at') - F('token__served_at'),
            output_field=DurationField(),
        )
        svc_rows = (
            period_history.filter(
                actor_id__in=user_ids,
                action=TokenHistory.Action.COMPLETED,
                token__served_at__isnull=False,
                token__completed_at__isnull=False,
            )
            .values('actor_id')
            .annotate(avg_service=Avg(service_expr))
        )
        for row in svc_rows:
            if row['actor_id'] in stats_by_actor:
                stats_by_actor[row['actor_id']]['average_service_minutes'] = (
                    _duration_to_minutes(row['avg_service'])
                )

    staff_data = []
    for member in staff_list:
        metrics = (
            stats_by_actor.get(member.user_id)
            if member.user_id is not None
            else None
        ) or {
            'tokens_handled': 0,
            'completed_tokens': 0,
            'skipped_tokens': 0,
            'average_service_minutes': None,
        }
        staff_data.append(
            {
                'staff_id': member.id,
                'full_name': member.full_name,
                'role': member.role,
                'is_active': member.is_active,
                'has_account': member.user_id is not None,
                **metrics,
            }
        )

    # Check how many non-WAITING tokens in period lack TokenHistory actor attribution
    period_tokens = QueueToken.objects.filter(
        queue__organization=org,
        joined_at__range=(start_dt, end_dt),
    )
    unattributed_legacy = (
        period_tokens.exclude(status=QueueToken.Status.WAITING)
        .exclude(
            history__action__in=handled_actions,
            history__actor__isnull=False,
        )
        .count()
    )
    owner_handled = (
        period_history.filter(
            actor_id=org.owner_id,
            action__in=handled_actions,
        )
        .values('token_id')
        .distinct()
        .count()
        if org.owner_id
        else 0
    )

    return {
        'staff': staff_data,
        'attribution_summary': {
            'owner_handled_tokens': owner_handled,
            'unattributed_tokens_count': unattributed_legacy,
            'note': (
                'Staff metrics are strictly attributed using TokenHistory actor records. '
                'Owner-operated tokens and legacy pre-audit tokens without actor history '
                'are not attributed to staff members.'
            ),
        },
    }


def get_queue_performance(org: Organization, date_range: dict) -> dict:
    """Return per-queue performance metrics and capacity utilization."""
    start_dt = date_range['start_dt']
    end_dt = date_range['end_dt']

    in_range = Q(tokens__joined_at__range=(start_dt, end_dt))
    wait_expr = ExpressionWrapper(
        F('tokens__served_at') - F('tokens__joined_at'),
        output_field=DurationField(),
    )
    service_expr = ExpressionWrapper(
        F('tokens__completed_at') - F('tokens__served_at'),
        output_field=DurationField(),
    )

    queues_qs = (
        Queue.objects.filter(organization=org)
        .select_related('counter')
        .annotate(
            total_joined=Count('tokens', filter=in_range),
            completed=Count(
                'tokens',
                filter=in_range & Q(tokens__status=QueueToken.Status.COMPLETED),
            ),
            skipped=Count(
                'tokens',
                filter=in_range & Q(tokens__status=QueueToken.Status.SKIPPED),
            ),
            waiting=Count(
                'tokens',
                filter=in_range & Q(tokens__status=QueueToken.Status.WAITING),
            ),
            serving=Count(
                'tokens',
                filter=in_range & Q(tokens__status=QueueToken.Status.SERVING),
            ),
            cancelled=Count(
                'tokens',
                filter=in_range
                & Q(
                    tokens__status__in=[
                        QueueToken.Status.CANCELLED,
                        QueueToken.Status.NO_SHOW,
                    ]
                ),
            ),
            live_waiting=Count(
                'tokens',
                filter=Q(tokens__status=QueueToken.Status.WAITING),
            ),
            avg_wait=Avg(
                wait_expr,
                filter=in_range & Q(tokens__served_at__isnull=False),
            ),
            max_wait=Max(
                wait_expr,
                filter=in_range & Q(tokens__served_at__isnull=False),
            ),
            avg_service=Avg(
                service_expr,
                filter=in_range
                & Q(
                    tokens__served_at__isnull=False,
                    tokens__completed_at__isnull=False,
                ),
            ),
        )
        .order_by('created_at', 'id')
    )

    results = []
    for queue in queues_qs:
        live_waiting = queue.live_waiting or 0
        utilization = (
            round((live_waiting / queue.max_capacity) * 100.0, 1)
            if queue.max_capacity
            else None
        )
        results.append(
            {
                'queue_id': queue.id,
                'name': queue.name,
                'code_prefix': queue.code_prefix,
                'status': queue.status,
                'is_active': queue.is_active,
                'counter_name': queue.counter.name if queue.counter else 'All Active Counters',
                'max_capacity': queue.max_capacity,
                'live_waiting': live_waiting,
                'capacity_utilization_percent': utilization,
                'total_joined': queue.total_joined or 0,
                'completed': queue.completed or 0,
                'skipped': queue.skipped or 0,
                'waiting': queue.waiting or 0,
                'serving': queue.serving or 0,
                'cancelled': queue.cancelled or 0,
                'average_waiting_minutes': _duration_to_minutes(queue.avg_wait),
                'max_waiting_minutes': _duration_to_minutes(queue.max_wait),
                'average_service_minutes': _duration_to_minutes(queue.avg_service),
                'status_distribution': {
                    'WAITING': queue.waiting or 0,
                    'SERVING': queue.serving or 0,
                    'SKIPPED': queue.skipped or 0,
                    'COMPLETED': queue.completed or 0,
                    'CANCELLED': queue.cancelled or 0,
                },
            }
        )

    return {'queues': results}


def build_export_table(
    org: Organization,
    report_type: str,
    date_range: dict,
) -> tuple[str, list[str], list[list[str]], list[str]]:
    """Build report title, headers, rows, and summary lines for CSV/PDF export."""
    overview = get_overview_analytics(org, date_range)
    p = overview['period_summary']
    summary_lines = [
        (
            f"Total Tokens: {p['total_tokens']} | Completed: {p['completed_tokens']} | "
            f"Skipped: {p['skipped_tokens']} | Completion Rate: {p['completion_rate_percent']}%"
        ),
        (
            f"Avg Wait: {p['average_waiting_minutes'] if p['average_waiting_minutes'] is not None else 'N/A'}m | "
            f"Avg Service: {p['average_service_minutes'] if p['average_service_minutes'] is not None else 'N/A'}m"
        ),
    ]

    if report_type == 'token_history':
        headers = [
            'Token',
            'Queue',
            'Counter',
            'Status',
            'Customer',
            'Joined At',
            'Wait(m)',
            'Service(m)',
        ]
        tokens = (
            QueueToken.objects.filter(
                queue__organization=org,
                joined_at__range=(date_range['start_dt'], date_range['end_dt']),
            )
            .select_related('queue', 'served_by_counter', 'queue__counter')
            .order_by('-joined_at', '-id')
        )
        rows = []
        for tok in tokens:
            counter = tok.served_by_counter or tok.queue.counter
            wait_min = (
                _duration_to_minutes(tok.served_at - tok.joined_at)
                if tok.served_at
                else None
            )
            svc_min = (
                _duration_to_minutes(tok.completed_at - tok.served_at)
                if tok.served_at and tok.completed_at
                else None
            )
            rows.append(
                [
                    tok.token_code,
                    tok.queue.name,
                    counter.name if counter else 'Main Desk',
                    tok.status,
                    tok.customer_name,
                    timezone.localtime(tok.joined_at).strftime('%Y-%m-%d %H:%M'),
                    str(wait_min) if wait_min is not None else 'N/A',
                    str(svc_min) if svc_min is not None else 'N/A',
                ]
            )
        return 'Token History Report', headers, rows, summary_lines

    if report_type == 'queue_performance':
        headers = [
            'Queue',
            'Prefix',
            'Status',
            'Joined',
            'Done',
            'Skipped',
            'AvgWait(m)',
            'AvgSvc(m)',
            'Util%',
        ]
        data = get_queue_performance(org, date_range)['queues']
        rows = [
            [
                q['name'],
                q['code_prefix'],
                q['status'],
                str(q['total_joined']),
                str(q['completed']),
                str(q['skipped']),
                str(q['average_waiting_minutes']) if q['average_waiting_minutes'] is not None else 'N/A',
                str(q['average_service_minutes']) if q['average_service_minutes'] is not None else 'N/A',
                f"{q['capacity_utilization_percent']}%" if q['capacity_utilization_percent'] is not None else 'Unlim',
            ]
            for q in data
        ]
        return 'Queue Performance Report', headers, rows, summary_lines

    if report_type == 'counter_performance':
        headers = [
            'Counter',
            'Active',
            'Handled',
            'Done',
            'Skipped',
            'AvgWait(m)',
            'AvgSvc(m)',
            'Workload',
        ]
        data = get_counter_performance(org, date_range)['counters']
        rows = [
            [
                c['name'],
                'Yes' if c['is_active'] else 'No',
                str(c['tokens_handled']),
                str(c['completed_tokens']),
                str(c['skipped_tokens']),
                str(c['average_waiting_minutes']) if c['average_waiting_minutes'] is not None else 'N/A',
                str(c['average_service_minutes']) if c['average_service_minutes'] is not None else 'N/A',
                str(c['current_workload']),
            ]
            for c in data
        ]
        return 'Counter Performance Report', headers, rows, summary_lines

    if report_type == 'staff_performance':
        headers = [
            'Staff Member',
            'Role',
            'Active',
            'Handled',
            'Done',
            'Skipped',
            'AvgSvc(m)',
        ]
        data = get_staff_performance(org, date_range)['staff']
        rows = [
            [
                s['full_name'],
                s['role'],
                'Yes' if s['is_active'] else 'No',
                str(s['tokens_handled']),
                str(s['completed_tokens']),
                str(s['skipped_tokens']),
                str(s['average_service_minutes']) if s['average_service_minutes'] is not None else 'N/A',
            ]
            for s in data
        ]
        return 'Staff Performance Report', headers, rows, summary_lines

    if report_type == 'period_summary':
        headers = [
            'Granularity',
            'Period',
            'Total',
            'Completed',
            'Skipped',
            'Waiting',
            'Serving',
            'Cancelled',
        ]
        trends = get_trends_and_peaks(org, date_range)
        rows = []
        for gran, key in (('Daily', 'daily'), ('Monthly', 'monthly')):
            for item in trends[key]:
                rows.append(
                    [
                        gran,
                        item['period'],
                        str(item['total']),
                        str(item['completed']),
                        str(item['skipped']),
                        str(item['waiting']),
                        str(item['serving']),
                        str(item['cancelled']),
                    ]
                )
        return 'Daily & Monthly Summary Report', headers, rows, summary_lines

    raise ValidationError(
        {
            'report': (
                f'Unsupported report "{report_type}". Expected one of: '
                'token_history, queue_performance, counter_performance, '
                'staff_performance, period_summary.'
            )
        }
    )


def render_csv_bytes(headers: list[str], rows: list[list[str]]) -> bytes:
    """Serialize report table rows into UTF-8 CSV bytes."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode('utf-8')


def render_pdf_bytes(
    org: Organization,
    title: str,
    date_range: dict,
    summary_lines: list[str],
    headers: list[str],
    rows: list[list[str]],
) -> bytes:
    """Render report table rows into a formatted PDF document."""
    date_label = f"{date_range['start_date']} to {date_range['end_date']}"
    generated_label = timezone.localtime(timezone.now()).strftime('%Y-%m-%d %H:%M %Z')
    return build_analytics_pdf(
        title=title,
        organization_name=org.name,
        organization_category=org.category,
        date_range_label=date_label,
        generated_at_label=generated_label,
        summary_lines=summary_lines,
        headers=headers,
        rows=rows,
    )
