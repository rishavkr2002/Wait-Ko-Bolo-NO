"""URL routes for the Wait Ko Bolo NO (WKBN) core API."""

from django.urls import path

from .auth_views import CurrentUserView, LoginView, LogoutView, RegisterView
from .views import (
    CallNextTokenView,
    HealthCheckView,
    JoinQueueView,
    OrganizationDetailView,
    OrganizationListCreateView,
    QueueDetailView,
    QueueListCreateView,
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
    path('queues/', QueueListCreateView.as_view(), name='queue-list-create'),
    path('queues/<int:pk>/', QueueDetailView.as_view(), name='queue-detail'),
    path('queues/<int:pk>/join/', JoinQueueView.as_view(), name='queue-join'),
    path(
        'queues/<int:pk>/call-next/',
        CallNextTokenView.as_view(),
        name='queue-call-next',
    ),
    path(
        'tokens/<str:identifier>/',
        TokenTrackingView.as_view(),
        name='token-tracking',
    ),
]
