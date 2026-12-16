"""Notification service abstraction and provider interfaces for WKBN."""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

from .models import NotificationEvent, QueueToken

logger = logging.getLogger('wkbn.notifications')


@dataclass(frozen=True)
class NotificationDeliveryResult:
    """Result returned by a notification delivery provider."""

    channel: str
    delivery_status: str
    provider_name: str
    detail_message: str


class BaseNotificationProvider(ABC):
    """Abstract interface for email and SMS notification delivery providers."""

    channel: str = NotificationEvent.Channel.NONE
    provider_name: str = 'none'

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when real delivery credentials and transport are ready."""

    @abstractmethod
    def send(self, recipient: str, subject: str, body: str) -> NotificationDeliveryResult:
        """Attempt notification delivery without leaking PII in logs."""


class NullEmailProvider(BaseNotificationProvider):
    """Fallback email provider used until an external email transport is configured."""

    channel = NotificationEvent.Channel.EMAIL
    provider_name = 'unconfigured-email'

    @property
    def is_configured(self) -> bool:
        return False

    def send(self, recipient: str, subject: str, body: str) -> NotificationDeliveryResult:
        return NotificationDeliveryResult(
            channel=NotificationEvent.Channel.NONE,
            delivery_status=NotificationEvent.DeliveryStatus.NOT_CONFIGURED,
            provider_name=self.provider_name,
            detail_message='Notification delivery is not enabled (email provider not configured).',
        )


class NullSMSProvider(BaseNotificationProvider):
    """Fallback SMS provider used until an external SMS transport is configured."""

    channel = NotificationEvent.Channel.SMS
    provider_name = 'unconfigured-sms'

    @property
    def is_configured(self) -> bool:
        return False

    def send(self, recipient: str, subject: str, body: str) -> NotificationDeliveryResult:
        return NotificationDeliveryResult(
            channel=NotificationEvent.Channel.NONE,
            delivery_status=NotificationEvent.DeliveryStatus.NOT_CONFIGURED,
            provider_name=self.provider_name,
            detail_message='Notification delivery is not enabled (SMS provider not configured).',
        )


class NotificationService:
    """Coordinates token lifecycle notification events separately from providers."""

    def __init__(
        self,
        email_provider: BaseNotificationProvider | None = None,
        sms_provider: BaseNotificationProvider | None = None,
    ):
        self.email_provider = email_provider or NullEmailProvider()
        self.sms_provider = sms_provider or NullSMSProvider()

    def get_capabilities(self) -> dict:
        email_enabled = self.email_provider.is_configured
        sms_enabled = self.sms_provider.is_configured
        delivery_enabled = email_enabled or sms_enabled
        return {
            'delivery_enabled': delivery_enabled,
            'email_enabled': email_enabled,
            'sms_enabled': sms_enabled,
            'status_message': (
                'External notification delivery is active.'
                if delivery_enabled
                else 'Notification delivery is not enabled (no SMS or Email provider configured).'
            ),
        }

    def record_token_event(
        self,
        token: QueueToken,
        event_type: str,
    ) -> NotificationEvent:
        """Record a token notification event and dispatch only if a provider is configured."""
        capabilities = self.get_capabilities()
        if not capabilities['delivery_enabled']:
            event = NotificationEvent.objects.create(
                organization=token.queue.organization,
                queue=token.queue,
                token=token,
                event_type=event_type,
                channel=NotificationEvent.Channel.NONE,
                delivery_status=NotificationEvent.DeliveryStatus.NOT_CONFIGURED,
                provider_name='none',
                detail_message=capabilities['status_message'],
            )
            logger.info(
                'Recorded notification event %s for token %s (delivery not configured).',
                event_type,
                token.token_code,
            )
            return event

        # If a real SMS/Email provider is wired in future, send without logging PII.
        provider = (
            self.sms_provider
            if self.sms_provider.is_configured and token.customer_phone
            else self.email_provider
        )
        result = provider.send(
            recipient=token.customer_phone,
            subject=f'WKBN Token Update: {token.token_code}',
            body=f'Token {token.token_code} event: {event_type}',
        )
        event = NotificationEvent.objects.create(
            organization=token.queue.organization,
            queue=token.queue,
            token=token,
            event_type=event_type,
            channel=result.channel,
            delivery_status=result.delivery_status,
            provider_name=result.provider_name,
            detail_message=result.detail_message,
        )
        logger.info(
            'Notification event %s for token %s via %s -> %s',
            event_type,
            token.token_code,
            result.provider_name,
            result.delivery_status,
        )
        return event


notification_service = NotificationService()
