"""URL routes for the Wait Ko Bolo NO (WKBN) core API."""

from django.urls import path

from .analytics_views import (
    AnalyticsExportView,
    AnalyticsOverviewView,
    AnalyticsPerformanceView,
    AnalyticsTrendsView,
)
from .auth_views import CurrentUserView, LoginView, LogoutView, RegisterView
from .notification_views import (
    MarkAllInAppNotificationsReadView,
    MarkInAppNotificationReadView,
    NotificationCenterView,
    OrganizationNotificationSettingsView,
    PublicTokenPreferencesView,
    RetryNotificationEventView,
)
from .views import (
    CallNextTokenView,
    CompleteTokenView,
    HealthCheckView,
    JoinQueueView,
    NotificationStatusView,
    OrganizationDetailView,
    OrganizationListCreateView,
    PublicDisplayBoardView,
    PublicQueueDetailView,
    PublicQueueJoinView,
    PublicTokenTrackingView,
    QueueDetailView,
    QueueListCreateView,
    QueuePauseView,
    QueueResumeView,
    RecallTokenView,
    ServiceCounterDetailView,
    ServiceCounterListCreateView,
    SkipTokenView,
    StaffMemberDetailView,
    StaffMemberListCreateView,
    TokenTrackingView,
)

urlpatterns = [
    path('health/', HealthCheckView.as_view(), name='api-health'),
    path('auth/register/', RegisterView.as_view(), name='auth-register'),
    path('auth/login/', LoginView.as_view(), name='auth-login'),
    path('auth/logout/', LogoutView.as_view(), name='auth-logout'),
    path('auth/me/', CurrentUserView.as_view(), name='auth-me'),
    path(
        'organizations/',
        OrganizationListCreateView.as_view(),
        name='organization-list-create',
    ),
    path(
        'organizations/<int:pk>/',
        OrganizationDetailView.as_view(),
        name='organization-detail',
    ),
    path(
        'counters/',
        ServiceCounterListCreateView.as_view(),
        name='counter-list-create',
    ),
    path(
        'counters/<int:pk>/',
        ServiceCounterDetailView.as_view(),
        name='counter-detail',
    ),
    path(
        'staff/',
        StaffMemberListCreateView.as_view(),
        name='staff-list-create',
    ),
    path(
        'staff/<int:pk>/',
        StaffMemberDetailView.as_view(),
        name='staff-detail',
    ),
    path('queues/', QueueListCreateView.as_view(), name='queue-list-create'),
    path('queues/<int:pk>/', QueueDetailView.as_view(), name='queue-detail'),
    path('queues/<int:pk>/pause/', QueuePauseView.as_view(), name='queue-pause'),
    path('queues/<int:pk>/resume/', QueueResumeView.as_view(), name='queue-resume'),
    path('queues/<int:pk>/join/', JoinQueueView.as_view(), name='queue-join'),
    path(
        'queues/<int:pk>/call-next/',
        CallNextTokenView.as_view(),
        name='queue-call-next',
    ),
    path(
        'tokens/<int:pk>/skip/',
        SkipTokenView.as_view(),
        name='token-skip',
    ),
    path(
        'tokens/<int:pk>/recall/',
        RecallTokenView.as_view(),
        name='token-recall',
    ),
    path(
        'tokens/<int:pk>/complete/',
        CompleteTokenView.as_view(),
        name='token-complete',
    ),
    path(
        'tokens/<str:identifier>/',
        TokenTrackingView.as_view(),
        name='token-tracking',
    ),
    # Step 6: Public Customer Queue, Ticket, Tracking, Display Board & Notifications
    path(
        'public/queues/<slug:public_slug>/',
        PublicQueueDetailView.as_view(),
        name='public-queue-detail',
    ),
    path(
        'public/queues/<slug:public_slug>/join/',
        PublicQueueJoinView.as_view(),
        name='public-queue-join',
    ),
    path(
        'public/tokens/<uuid:tracking_token>/',
        PublicTokenTrackingView.as_view(),
        name='public-token-tracking',
    ),
    path(
        'public/tokens/<uuid:tracking_token>/preferences/',
        PublicTokenPreferencesView.as_view(),
        name='public-token-preferences',
    ),
    path(
        'public/display/<slug:org_slug>/',
        PublicDisplayBoardView.as_view(),
        name='public-display-board',
    ),
    path(
        'notifications/',
        NotificationStatusView.as_view(),
        name='notification-status',
    ),
    # Step 8: Notification Center, Settings, Preferences & Delivery Monitoring
    path(
        'notifications/center/',
        NotificationCenterView.as_view(),
        name='notification-center',
    ),
    path(
        'notifications/in-app/<int:pk>/read/',
        MarkInAppNotificationReadView.as_view(),
        name='notification-in-app-read',
    ),
    path(
        'notifications/in-app/mark-all-read/',
        MarkAllInAppNotificationsReadView.as_view(),
        name='notification-in-app-mark-all-read',
    ),
    path(
        'notifications/settings/',
        OrganizationNotificationSettingsView.as_view(),
        name='notification-settings',
    ),
    path(
        'notifications/events/<int:pk>/retry/',
        RetryNotificationEventView.as_view(),
        name='notification-event-retry',
    ),
    # Step 7: Analytics & Business Intelligence
    path(
        'analytics/overview/',
        AnalyticsOverviewView.as_view(),
        name='analytics-overview',
    ),
    path(
        'analytics/trends/',
        AnalyticsTrendsView.as_view(),
        name='analytics-trends',
    ),
    path(
        'analytics/performance/',
        AnalyticsPerformanceView.as_view(),
        name='analytics-performance',
    ),
    path(
        'analytics/export/',
        AnalyticsExportView.as_view(),
        name='analytics-export',
    ),
]
