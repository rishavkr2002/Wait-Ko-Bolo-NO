"""URL routes for the Wait Ko Bolo NO (WKBN) core API."""

from django.urls import path

from .views import (
    CallNextTokenView,
    HealthCheckView,
    JoinQueueView,
    OrganizationListCreateView,
    QueueDetailView,
    QueueListCreateView,
    TokenTrackingView,
)

urlpatterns = [
    path('health/', HealthCheckView.as_view(), name='api-health'),
    path('organizations/', OrganizationListCreateView.as_view(), name='organization-list-create'),
    path('queues/', QueueListCreateView.as_view(), name='queue-list-create'),
    path('queues/<int:pk>/', QueueDetailView.as_view(), name='queue-detail'),
    path('queues/<int:pk>/join/', JoinQueueView.as_view(), name='queue-join'),
    path('queues/<int:pk>/call-next/', CallNextTokenView.as_view(), name='queue-call-next'),
    path('tokens/<str:identifier>/', TokenTrackingView.as_view(), name='token-tracking'),
]
