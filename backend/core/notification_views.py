"""API views for Step 8 notifications, preferences, settings, and delivery monitoring."""

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import InAppNotification, NotificationEvent, Organization, QueueToken
from .notifications import notification_service
from .permissions import user_can_manage_queues, user_can_view_organization
from .serializers import (
    CustomerNotificationPreferenceSerializer,
    InAppNotificationSerializer,
    NotificationEventSerializer,
    OrganizationNotificationSettingsSerializer,
)
from .throttles import (
    NotificationRetryThrottle,
    PublicPreferencesWriteThrottle,
    PublicTrackRateThrottle,
    SensitiveWriteThrottle,
)


def _resolve_authorized_org(request, org_id_raw: str | int | None) -> Organization:
    if org_id_raw in (None, ''):
        raise ValidationError({'organization': 'Organization ID is required.'})
    if not str(org_id_raw).isdigit():
        raise ValidationError({'organization': 'Invalid organization ID.'})
    org = get_object_or_404(Organization, pk=int(org_id_raw))
    if not user_can_view_organization(request.user, org):
        raise PermissionDenied(
            'You do not have permission to access notifications for this organization.'
        )
    return org


class NotificationCenterView(APIView):
    """Combined in-app notification inbox and delivery monitoring summary for org users."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        org_param = request.query_params.get('organization')
        selected_org = None
        if org_param:
            selected_org = _resolve_authorized_org(request, org_param)

        accessible_orgs_filter = Q(organization__owner=user) | Q(
            organization__staff_members__user=user,
            organization__staff_members__is_active=True,
        )

        in_app_qs = InAppNotification.objects.select_related('queue', 'token').filter(
            recipient=user
        )
        events_qs = NotificationEvent.objects.select_related(
            'queue', 'token', 'organization'
        ).filter(accessible_orgs_filter)

        if selected_org is not None:
            in_app_qs = in_app_qs.filter(organization=selected_org)
            events_qs = events_qs.filter(organization=selected_org)

        unread_count = in_app_qs.filter(is_read=False).count()
        in_app_items = list(in_app_qs[:30])

        # Compute delivery summary across all authorized org events (before status/channel UI filter)
        distinct_events = events_qs.distinct()
        grouped_counts = distinct_events.values('delivery_status').annotate(total=Count('id'))
        count_map = {row['delivery_status']: row['total'] for row in grouped_counts}
        delivery_summary = {
            'total': sum(count_map.values()),
            'pending': count_map.get(NotificationEvent.DeliveryStatus.PENDING, 0),
            'processing': count_map.get(NotificationEvent.DeliveryStatus.PROCESSING, 0),
            'sent': count_map.get(NotificationEvent.DeliveryStatus.SENT, 0),
            'delivered': count_map.get(NotificationEvent.DeliveryStatus.DELIVERED, 0),
            'failed': count_map.get(NotificationEvent.DeliveryStatus.FAILED, 0),
            'not_configured': count_map.get(NotificationEvent.DeliveryStatus.NOT_CONFIGURED, 0),
            'cancelled': count_map.get(NotificationEvent.DeliveryStatus.CANCELLED, 0),
        }

        status_filter = (request.query_params.get('delivery_status') or '').strip().upper()
        channel_filter = (request.query_params.get('channel') or '').strip().upper()
        filtered_events = distinct_events
        if status_filter:
            filtered_events = filtered_events.filter(delivery_status=status_filter)
        if channel_filter:
            filtered_events = filtered_events.filter(channel=channel_filter)

        recent_events = list(filtered_events[:40])

        can_manage = (
            user_can_manage_queues(user, selected_org)
            if selected_org is not None
            else False
        )

        return Response(
            {
                'capabilities': notification_service.get_capabilities(),
                'unread_count': unread_count,
                'can_manage_settings': can_manage,
                'in_app_notifications': InAppNotificationSerializer(
                    in_app_items, many=True
                ).data,
                'delivery_summary': delivery_summary,
                'delivery_events': NotificationEventSerializer(
                    recent_events, many=True
                ).data,
            }
        )


class MarkInAppNotificationReadView(APIView):
    """Mark a single in-app notification belonging to the current user as read."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk: int):
        item = get_object_or_404(InAppNotification, pk=pk)
        if item.recipient_id != request.user.id:
            raise PermissionDenied('You can only update your own notifications.')
        if not item.is_read:
            item.is_read = True
            item.read_at = timezone.now()
            item.save(update_fields=['is_read', 'read_at'])
        return Response(InAppNotificationSerializer(item).data)


class MarkAllInAppNotificationsReadView(APIView):
    """Mark all unread in-app notifications for the current user as read."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        org_param = (
            request.data.get('organization')
            if hasattr(request, 'data') and request.data.get('organization')
            else request.query_params.get('organization')
        )
        qs = InAppNotification.objects.filter(recipient=request.user, is_read=False)
        if org_param:
            org = _resolve_authorized_org(request, org_param)
            qs = qs.filter(organization=org)
        updated = qs.update(is_read=True, read_at=timezone.now())
        return Response({'marked_read': updated})


class OrganizationNotificationSettingsView(APIView):
    """Read or update organization-level notification channels, events, and retry settings."""

    permission_classes = [IsAuthenticated]

    def get_throttles(self):
        if self.request.method != 'GET':
            return [SensitiveWriteThrottle()]
        return super().get_throttles()

    def get(self, request):
        org = _resolve_authorized_org(
            request, request.query_params.get('organization')
        )
        org_settings = notification_service.get_or_create_org_settings(org)
        return Response(OrganizationNotificationSettingsSerializer(org_settings).data)

    def patch(self, request):
        org_raw = request.query_params.get('organization') or request.data.get('organization')
        org = _resolve_authorized_org(request, org_raw)
        if not user_can_manage_queues(request.user, org):
            raise PermissionDenied(
                'Only organization owners or managers can update notification settings.'
            )
        org_settings = notification_service.get_or_create_org_settings(org)
        serializer = OrganizationNotificationSettingsSerializer(
            org_settings, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class RetryNotificationEventView(APIView):
    """Safely retry a failed or previously unconfigured delivery event."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [NotificationRetryThrottle]

    def post(self, request, pk: int):
        event = get_object_or_404(
            NotificationEvent.objects.select_related('organization', 'queue', 'token'),
            pk=pk,
        )
        if event.organization is None or not user_can_manage_queues(
            request.user, event.organization
        ):
            raise PermissionDenied(
                'Only authorized organization owners or managers can retry notifications.'
            )
        ok, message, updated = notification_service.retry_event(event)
        http_status = status.HTTP_200_OK if ok else status.HTTP_400_BAD_REQUEST
        return Response(
            {
                'detail': message,
                'event': NotificationEventSerializer(updated).data,
            },
            status=http_status,
        )


class PublicTokenPreferencesView(APIView):
    """Public customer endpoint for reading/updating alert consent by tracking UUID."""

    permission_classes = [AllowAny]

    def get_throttles(self):
        if self.request.method in ('PATCH', 'PUT', 'POST'):
            return [PublicPreferencesWriteThrottle()]
        return [PublicTrackRateThrottle()]

    def get(self, request, tracking_token):
        token = get_object_or_404(
            QueueToken.objects.select_related('queue', 'queue__organization'),
            tracking_token=tracking_token,
        )
        pref = notification_service.get_or_create_token_preference(token)
        return Response(
            {
                'token_code': token.token_code,
                'capabilities': notification_service.get_capabilities(),
                'preferences': CustomerNotificationPreferenceSerializer(pref).data,
            }
        )

    def patch(self, request, tracking_token):
        token = get_object_or_404(
            QueueToken.objects.select_related('queue', 'queue__organization'),
            tracking_token=tracking_token,
        )
        pref = notification_service.get_or_create_token_preference(token)
        serializer = CustomerNotificationPreferenceSerializer(
            pref, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {
                'detail': 'Notification preferences saved.',
                'token_code': token.token_code,
                'capabilities': notification_service.get_capabilities(),
                'preferences': serializer.data,
            }
        )
