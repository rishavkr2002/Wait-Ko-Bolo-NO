"""Analytics and CSV/PDF export API views for Wait Ko Bolo NO (WKBN)."""

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .analytics import (
    build_export_table,
    get_counter_performance,
    get_overview_analytics,
    get_queue_performance,
    get_staff_performance,
    get_trends_and_peaks,
    render_csv_bytes,
    render_pdf_bytes,
    resolve_date_range,
)
from .models import Organization
from .permissions import user_owns_organization


def _resolve_owned_organization(request) -> Organization:
    """Resolve target organization and enforce strict owner-only access."""
    org_id = request.query_params.get('organization')
    if org_id is not None and org_id != '':
        if not str(org_id).isdigit():
            raise ValidationError({'organization': 'Invalid organization ID.'})
        org = get_object_or_404(Organization, pk=int(org_id))
        if not user_owns_organization(request.user, org):
            raise PermissionDenied(
                'Only the organization owner can access organization analytics.'
            )
        return org

    org = Organization.objects.filter(owner=request.user).order_by('id').first()
    if org is None:
        raise PermissionDenied(
            'No owned organization found for analytics access.'
        )
    return org


class AnalyticsOverviewView(APIView):
    """Return live queue counts and date-filtered KPI summary for an organization."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        org = _resolve_owned_organization(request)
        date_range = resolve_date_range(request.query_params)
        return Response(
            get_overview_analytics(org, date_range),
            status=status.HTTP_200_OK,
        )


class AnalyticsTrendsView(APIView):
    """Return daily/weekly/monthly trends and peak-hour/weekday distributions."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        org = _resolve_owned_organization(request)
        date_range = resolve_date_range(request.query_params)
        payload = get_trends_and_peaks(org, date_range)
        payload['date_range'] = {
            'preset': date_range['preset'],
            'start_date': date_range['start_date'],
            'end_date': date_range['end_date'],
            'timezone': date_range['timezone'],
        }
        return Response(payload, status=status.HTTP_200_OK)


class AnalyticsPerformanceView(APIView):
    """Return counter, staff, and queue performance analytics for an organization."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        org = _resolve_owned_organization(request)
        date_range = resolve_date_range(request.query_params)
        counter_perf = get_counter_performance(org, date_range)
        staff_perf = get_staff_performance(org, date_range)
        queue_perf = get_queue_performance(org, date_range)

        return Response(
            {
                'date_range': {
                    'preset': date_range['preset'],
                    'start_date': date_range['start_date'],
                    'end_date': date_range['end_date'],
                    'timezone': date_range['timezone'],
                },
                'counters': counter_perf['counters'],
                'counter_trends': counter_perf['trends'],
                'staff': staff_perf['staff'],
                'staff_attribution': staff_perf['attribution_summary'],
                'queues': queue_perf['queues'],
            },
            status=status.HTTP_200_OK,
        )


class AnalyticsExportView(APIView):
    """Export organization analytics reports as CSV or formatted PDF."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        org = _resolve_owned_organization(request)
        date_range = resolve_date_range(request.query_params)
        report_type = (
            request.query_params.get('report') or 'token_history'
        ).strip().lower()
        export_format = (
            request.query_params.get('export_format') or 'csv'
        ).strip().lower()

        if export_format not in ('csv', 'pdf'):
            raise ValidationError(
                {'export_format': 'export_format must be "csv" or "pdf".'}
            )

        title, headers, rows, summary_lines = build_export_table(
            org, report_type, date_range
        )
        filename = f'wkbn-{org.slug}-{report_type}-{date_range["start_date"]}-to-{date_range["end_date"]}.{export_format}'

        if export_format == 'csv':
            content = render_csv_bytes(headers, rows)
            response = HttpResponse(content, content_type='text/csv; charset=utf-8')
        else:
            content = render_pdf_bytes(
                org, title, date_range, summary_lines, headers, rows
            )
            response = HttpResponse(content, content_type='application/pdf')

        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response
