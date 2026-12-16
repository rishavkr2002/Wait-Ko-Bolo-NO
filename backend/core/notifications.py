"""Notification provider abstractions, customer messaging, and delivery worker for WKBN."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import timedelta
import json
import logging
import re
import smtplib
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.core.mail.message import make_msgid
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone
from django.utils.html import escape

from .models import (
    CustomerNotificationPreference,
    InAppNotification,
    NotificationEvent,
    Organization,
    OrganizationNotificationSettings,
    Queue,
    QueueToken,
    StaffMember,
)

logger = logging.getLogger(__name__)

E164_PHONE_REGEX = re.compile(r'^\+[1-9]\d{7,14}$')

EVENT_CHANNEL_ALIASES = {
    NotificationEvent.EventType.TOKEN_COMPLETED: {
        NotificationEvent.EventType.TOKEN_COMPLETED,
        NotificationEvent.EventType.SERVICE_COMPLETED,
    },
    NotificationEvent.EventType.SERVICE_COMPLETED: {
        NotificationEvent.EventType.SERVICE_COMPLETED,
        NotificationEvent.EventType.TOKEN_COMPLETED,
    },
    NotificationEvent.EventType.TOKEN_CALLED: {
        NotificationEvent.EventType.TOKEN_CALLED,
        NotificationEvent.EventType.SERVICE_STARTED,
    },
    NotificationEvent.EventType.SERVICE_STARTED: {
        NotificationEvent.EventType.SERVICE_STARTED,
        NotificationEvent.EventType.TOKEN_CALLED,
    },
    NotificationEvent.EventType.TOKEN_RECALLED: {
        NotificationEvent.EventType.TOKEN_RECALLED,
        NotificationEvent.EventType.TOKEN_CALLED,
    },
}

AUDIT_FALLBACK_EVENTS = {
    NotificationEvent.EventType.TOKEN_CALLED,
    NotificationEvent.EventType.TOKEN_SKIPPED,
    NotificationEvent.EventType.TOKEN_RECALLED,
    NotificationEvent.EventType.TOKEN_COMPLETED,
}


def mask_phone_number(phone: str) -> str:
    """Return a privacy-safe masked representation of a phone number for logs/messages."""
    digits = re.sub(r'\D', '', phone or '')
    if not digits:
        return ''
    if len(digits) <= 4:
        return '****'
    return f'***{digits[-4:]}'


def mask_email(email: str) -> str:
    """Return a privacy-safe masked email representation for logs."""
    cleaned = (email or '').strip()
    if '@' not in cleaned:
        return ''
    local, domain = cleaned.split('@', 1)
    prefix = local[:1] if local else '*'
    return f'{prefix}***@{domain}'


def normalize_phone_e164(raw_phone: str) -> str:
    """Normalize and validate an international E.164 phone number."""
    cleaned = re.sub(r'[\s\-\(\)\.]+', '', (raw_phone or '').strip())
    if not cleaned:
        return ''
    if cleaned.startswith('00'):
        cleaned = '+' + cleaned[2:]
    if not E164_PHONE_REGEX.match(cleaned):
        raise ValueError(
            'Enter a valid international phone number in E.164 format (e.g. +919876543210).'
        )
    return cleaned


def build_public_tracking_url(token: QueueToken, base_url: str | None = None) -> str:
    """Construct the customer-facing public tracking URL for a token."""
    resolved_base = (base_url or getattr(settings, 'FRONTEND_PUBLIC_URL', '') or '').rstrip('/')
    path = f'/track/{token.tracking_token}'
    return f'{resolved_base}{path}' if resolved_base else path


@dataclass(frozen=True)
class NotificationDeliveryResult:
    channel: str
    delivery_status: str
    provider_name: str
    detail_message: str
    provider_message_id: str = ''
    failure_reason: str = ''


class BaseNotificationProvider:
    channel: str = NotificationEvent.Channel.NONE
    provider_name: str = 'none'

    def is_configured(self) -> bool:
        return False

    def send(
        self,
        *,
        destination: str,
        subject: str,
        text_body: str,
        html_body: str = '',
    ) -> NotificationDeliveryResult:
        return NotificationDeliveryResult(
            channel=self.channel,
            delivery_status=NotificationEvent.DeliveryStatus.NOT_CONFIGURED,
            provider_name=self.provider_name,
            detail_message='No real notification delivery provider is configured.',
        )


class NullEmailProvider(BaseNotificationProvider):
    channel = NotificationEvent.Channel.EMAIL
    provider_name = 'none'

    def is_configured(self) -> bool:
        return False

    def send(
        self,
        *,
        destination: str,
        subject: str,
        text_body: str,
        html_body: str = '',
    ) -> NotificationDeliveryResult:
        return NotificationDeliveryResult(
            channel=self.channel,
            delivery_status=NotificationEvent.DeliveryStatus.NOT_CONFIGURED,
            provider_name=self.provider_name,
            detail_message=(
                'Email provider is not configured (set WKBN_EMAIL_HOST on backend).'
            ),
        )


class SMTPEmailProvider(BaseNotificationProvider):
    """Real transactional email provider using configurable SMTP credentials."""

    channel = NotificationEvent.Channel.EMAIL
    provider_name = 'smtp'

    def is_configured(self) -> bool:
        return bool(getattr(settings, 'WKBN_EMAIL_HOST', '').strip())

    def send(
        self,
        *,
        destination: str,
        subject: str,
        text_body: str,
        html_body: str = '',
    ) -> NotificationDeliveryResult:
        if not self.is_configured():
            return NullEmailProvider().send(
                destination=destination,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )

        if not destination or '@' not in destination:
            return NotificationDeliveryResult(
                channel=self.channel,
                delivery_status=NotificationEvent.DeliveryStatus.FAILED,
                provider_name=self.provider_name,
                detail_message='Invalid email destination address.',
                failure_reason='Missing or malformed recipient email address.',
            )

        message_id = make_msgid(domain='wkbn.local')
        from_email = getattr(
            settings,
            'WKBN_EMAIL_FROM',
            'Wait Ko Bolo NO <no-reply@wkbn.local>',
        )
        try:
            connection = get_connection(
                backend='django.core.mail.backends.smtp.EmailBackend',
                host=settings.WKBN_EMAIL_HOST,
                port=int(getattr(settings, 'WKBN_EMAIL_PORT', 587) or 587),
                username=getattr(settings, 'WKBN_EMAIL_HOST_USER', ''),
                password=getattr(settings, 'WKBN_EMAIL_HOST_PASSWORD', ''),
                use_tls=bool(getattr(settings, 'WKBN_EMAIL_USE_TLS', True)),
                timeout=10,
            )
            msg = EmailMultiAlternatives(
                subject=subject,
                body=text_body,
                from_email=from_email,
                to=[destination],
                headers={'Message-ID': message_id},
                connection=connection,
            )
            if html_body:
                msg.attach_alternative(html_body, 'text/html')
            sent_count = msg.send(fail_silently=False)
            if sent_count < 1:
                return NotificationDeliveryResult(
                    channel=self.channel,
                    delivery_status=NotificationEvent.DeliveryStatus.FAILED,
                    provider_name=self.provider_name,
                    detail_message='SMTP server rejected message delivery.',
                    failure_reason='SMTP send returned 0 delivered messages.',
                )
            logger.info(
                'Email notification sent via SMTP to %s (message_id=%s)',
                mask_email(destination),
                message_id,
            )
            return NotificationDeliveryResult(
                channel=self.channel,
                delivery_status=NotificationEvent.DeliveryStatus.SENT,
                provider_name=self.provider_name,
                provider_message_id=message_id[:128],
                detail_message=f'Sent email notification to {mask_email(destination)}.',
            )
        except (smtplib.SMTPException, OSError, ValueError) as exc:
            reason = str(exc).strip()[:240] or exc.__class__.__name__
            logger.warning(
                'SMTP delivery failed for %s: %s',
                mask_email(destination),
                reason,
            )
            return NotificationDeliveryResult(
                channel=self.channel,
                delivery_status=NotificationEvent.DeliveryStatus.FAILED,
                provider_name=self.provider_name,
                detail_message=f'SMTP delivery failed for {mask_email(destination)}.',
                failure_reason=reason,
            )


class NullSMSProvider(BaseNotificationProvider):
    channel = NotificationEvent.Channel.SMS
    provider_name = 'none'

    def is_configured(self) -> bool:
        return False

    def send(
        self,
        *,
        destination: str,
        subject: str,
        text_body: str,
        html_body: str = '',
    ) -> NotificationDeliveryResult:
        return NotificationDeliveryResult(
            channel=self.channel,
            delivery_status=NotificationEvent.DeliveryStatus.NOT_CONFIGURED,
            provider_name=self.provider_name,
            detail_message='SMS provider is not configured on backend.',
        )


class TwilioSMSProvider(BaseNotificationProvider):
    """Configurable Twilio REST API SMS provider (uses server-side credentials)."""

    channel = NotificationEvent.Channel.SMS
    provider_name = 'twilio'

    def is_configured(self) -> bool:
        return bool(
            getattr(settings, 'WKBN_TWILIO_ACCOUNT_SID', '').strip()
            and getattr(settings, 'WKBN_TWILIO_AUTH_TOKEN', '').strip()
            and getattr(settings, 'WKBN_SMS_FROM_NUMBER', '').strip()
        )

    def send(
        self,
        *,
        destination: str,
        subject: str,
        text_body: str,
        html_body: str = '',
    ) -> NotificationDeliveryResult:
        if not self.is_configured():
            return NullSMSProvider().send(
                destination=destination,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )

        try:
            normalized = normalize_phone_e164(destination)
        except ValueError as exc:
            return NotificationDeliveryResult(
                channel=self.channel,
                delivery_status=NotificationEvent.DeliveryStatus.FAILED,
                provider_name=self.provider_name,
                detail_message='SMS skipped due to invalid destination number.',
                failure_reason=str(exc)[:240],
            )

        sid = settings.WKBN_TWILIO_ACCOUNT_SID.strip()
        auth_token = settings.WKBN_TWILIO_AUTH_TOKEN.strip()
        from_number = settings.WKBN_SMS_FROM_NUMBER.strip()

        url = f'https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json'
        payload = urllib_parse.urlencode(
            {
                'To': normalized,
                'From': from_number,
                'Body': text_body[:1500],
            }
        ).encode('utf-8')
        creds = base64.b64encode(f'{sid}:{auth_token}'.encode('utf-8')).decode('ascii')
        req = urllib_request.Request(
            url,
            data=payload,
            method='POST',
            headers={
                'Authorization': f'Basic {creds}',
                'Content-Type': 'application/x-www-form-urlencoded',
            },
        )
        return _execute_sms_http_request(req, provider_name=self.provider_name, destination=normalized)


class WebhookSMSProvider(BaseNotificationProvider):
    """Generic configurable HTTP JSON SMS gateway provider."""

    channel = NotificationEvent.Channel.SMS
    provider_name = 'webhook'

    def is_configured(self) -> bool:
        return bool(
            getattr(settings, 'WKBN_SMS_API_URL', '').strip()
            and getattr(settings, 'WKBN_SMS_FROM_NUMBER', '').strip()
        )

    def send(
        self,
        *,
        destination: str,
        subject: str,
        text_body: str,
        html_body: str = '',
    ) -> NotificationDeliveryResult:
        if not self.is_configured():
            return NullSMSProvider().send(
                destination=destination,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )

        try:
            normalized = normalize_phone_e164(destination)
        except ValueError as exc:
            return NotificationDeliveryResult(
                channel=self.channel,
                delivery_status=NotificationEvent.DeliveryStatus.FAILED,
                provider_name=self.provider_name,
                detail_message='SMS skipped due to invalid destination number.',
                failure_reason=str(exc)[:240],
            )

        api_url = settings.WKBN_SMS_API_URL.strip()
        api_key = getattr(settings, 'WKBN_SMS_API_KEY', '').strip()
        from_number = settings.WKBN_SMS_FROM_NUMBER.strip()
        headers = {'Content-Type': 'application/json'}
        if api_key:
            headers['Authorization'] = f'Bearer {api_key}'

        body = json.dumps(
            {
                'to': normalized,
                'from': from_number,
                'message': text_body[:1500],
            }
        ).encode('utf-8')
        req = urllib_request.Request(api_url, data=body, method='POST', headers=headers)
        return _execute_sms_http_request(req, provider_name=self.provider_name, destination=normalized)


def _execute_sms_http_request(
    req: urllib_request.Request,
    *,
    provider_name: str,
    destination: str,
) -> NotificationDeliveryResult:
    """Execute SMS provider HTTP request cleanly with masked destination logging."""
    masked = mask_phone_number(destination)
    try:
        with urllib_request.urlopen(req, timeout=10) as resp:
            status_code = getattr(resp, 'status', 200)
            raw_body = resp.read().decode('utf-8', errors='replace')
    except urllib_error.HTTPError as exc:
        err_body = ''
        try:
            err_body = exc.read().decode('utf-8', errors='replace')
        except Exception:
            err_body = ''
        reason = f'HTTP {exc.code}: {err_body[:180] or exc.reason}'.strip()
        if exc.code == 429:
            reason = f'SMS provider rate limit exceeded (HTTP 429). {err_body[:140]}'.strip()
        logger.warning('SMS provider %s error for %s: HTTP %s', provider_name, masked, exc.code)
        return NotificationDeliveryResult(
            channel=NotificationEvent.Channel.SMS,
            delivery_status=NotificationEvent.DeliveryStatus.FAILED,
            provider_name=provider_name,
            detail_message=f'SMS delivery failed for {masked}.',
            failure_reason=reason[:240],
        )
    except (urllib_error.URLError, OSError, ValueError) as exc:
        reason = str(exc).strip()[:240] or exc.__class__.__name__
        logger.warning('SMS network error via %s for %s: %s', provider_name, masked, reason)
        return NotificationDeliveryResult(
            channel=NotificationEvent.Channel.SMS,
            delivery_status=NotificationEvent.DeliveryStatus.FAILED,
            provider_name=provider_name,
            detail_message=f'SMS gateway connection error for {masked}.',
            failure_reason=reason,
        )

    if status_code < 200 or status_code >= 300:
        return NotificationDeliveryResult(
            channel=NotificationEvent.Channel.SMS,
            delivery_status=NotificationEvent.DeliveryStatus.FAILED,
            provider_name=provider_name,
            detail_message=f'SMS provider returned HTTP {status_code}.',
            failure_reason=f'Unexpected HTTP {status_code} response.',
        )

    parsed_id = ''
    delivery_status = NotificationEvent.DeliveryStatus.SENT
    try:
        parsed = json.loads(raw_body) if raw_body.strip() else {}
        if isinstance(parsed, dict):
            parsed_id = str(
                parsed.get('sid')
                or parsed.get('message_id')
                or parsed.get('id')
                or ''
            ).strip()[:128]
            provider_state = str(parsed.get('status') or '').strip().lower()
            if provider_state == 'delivered':
                delivery_status = NotificationEvent.DeliveryStatus.DELIVERED
    except ValueError:
        parsed_id = ''

    logger.info(
        'SMS notification accepted by %s for %s (message_id=%s)',
        provider_name,
        masked,
        parsed_id or 'none',
    )
    return NotificationDeliveryResult(
        channel=NotificationEvent.Channel.SMS,
        delivery_status=delivery_status,
        provider_name=provider_name,
        provider_message_id=parsed_id,
        detail_message=f'SMS accepted by {provider_name} for {masked}.',
    )


def resolve_email_provider() -> BaseNotificationProvider:
    smtp = SMTPEmailProvider()
    return smtp if smtp.is_configured() else NullEmailProvider()


def resolve_sms_provider() -> BaseNotificationProvider:
    mode = getattr(settings, 'WKBN_SMS_PROVIDER', '').strip().lower()
    if mode == 'twilio':
        twilio = TwilioSMSProvider()
        return twilio if twilio.is_configured() else NullSMSProvider()
    if mode == 'webhook':
        webhook = WebhookSMSProvider()
        return webhook if webhook.is_configured() else NullSMSProvider()
    twilio = TwilioSMSProvider()
    if twilio.is_configured():
        return twilio
    webhook = WebhookSMSProvider()
    if webhook.is_configured():
        return webhook
    return NullSMSProvider()


def build_customer_message(
    *,
    token: QueueToken | None,
    queue: Queue,
    event_type: str,
    base_url: str | None = None,
) -> tuple[str, str, str]:
    """Build privacy-safe subject, plain-text, and HTML notification content."""
    business_name = queue.organization.name if queue.organization else 'Wait Ko Bolo NO'
    token_code = token.token_code if token else ''
    counter_name = (
        token.served_by_counter.name
        if (token and token.served_by_counter)
        else (queue.counter.name if queue.counter else 'Service Counter')
    )
    tracking_url = build_public_tracking_url(token, base_url=base_url) if token else ''

    people_ahead = None
    est_minutes = None
    if token and token.status == QueueToken.Status.WAITING:
        people_ahead = queue.tokens.filter(
            status=QueueToken.Status.WAITING,
            token_number__lt=token.token_number,
        ).count()
        avg_min = max(1, int(queue.avg_service_minutes or 5))
        est_minutes = (people_ahead + 1) * avg_min

    event_copy = {
        NotificationEvent.EventType.QUEUE_JOINED: (
            f'[{business_name}] Token {token_code} Confirmed - {queue.name}',
            f'You have joined {queue.name} at {business_name}. Your token is {token_code}.',
        ),
        NotificationEvent.EventType.APPROACHING_TURN: (
            f'[{business_name}] Almost Your Turn - Token {token_code}',
            f'Token {token_code} in {queue.name} is approaching service. Please head near the service area.',
        ),
        NotificationEvent.EventType.TOKEN_CALLED: (
            f'[{business_name}] Token {token_code} Called - Proceed to {counter_name}',
            f'Your token {token_code} has been called for {queue.name}. Please proceed to {counter_name}.',
        ),
        NotificationEvent.EventType.SERVICE_STARTED: (
            f'[{business_name}] Service Started - Token {token_code}',
            f'Service has started for token {token_code} at {counter_name}.',
        ),
        NotificationEvent.EventType.TOKEN_RECALLED: (
            f'[{business_name}] Reminder: Token {token_code} Recalled at {counter_name}',
            f'Token {token_code} is being recalled for {queue.name}. Please proceed immediately to {counter_name}.',
        ),
        NotificationEvent.EventType.TOKEN_SKIPPED: (
            f'[{business_name}] Token {token_code} Marked Skipped',
            f'Token {token_code} in {queue.name} was marked as skipped. Check your live status or contact the desk.',
        ),
        NotificationEvent.EventType.TOKEN_COMPLETED: (
            f'[{business_name}] Service Completed - Token {token_code}',
            f'Thank you for visiting {business_name}. Service for token {token_code} ({queue.name}) is complete.',
        ),
        NotificationEvent.EventType.SERVICE_COMPLETED: (
            f'[{business_name}] Service Completed - Token {token_code}',
            f'Thank you for visiting {business_name}. Service for token {token_code} ({queue.name}) is complete.',
        ),
        NotificationEvent.EventType.QUEUE_PAUSED: (
            f'[{business_name}] Queue Paused - {queue.name}',
            f'{queue.name} at {business_name} is temporarily paused. Your token {token_code} keeps its place in line.',
        ),
        NotificationEvent.EventType.QUEUE_RESUMED: (
            f'[{business_name}] Queue Resumed - {queue.name}',
            f'{queue.name} at {business_name} has resumed serving tokens. Track your live position below.',
        ),
    }
    subject, summary_line = event_copy.get(
        event_type,
        (
            f'[{business_name}] Queue Update ({queue.name})',
            f'Update for token {token_code} in {queue.name} at {business_name}.',
        ),
    )

    extra_lines = []
    if people_ahead is not None and est_minutes is not None:
        extra_lines.append(
            f'People ahead: {people_ahead} | Approximate wait: ~{est_minutes} min'
        )
    if tracking_url:
        extra_lines.append(f'Track live status: {tracking_url}')

    text_parts = [summary_line, *extra_lines, 'Wait Ko Bolo NO (WKBN) - Wait Less. Live More.']
    text_body = '\n\n'.join(text_parts)

    escaped_biz = escape(business_name)
    escaped_queue = escape(queue.name)
    escaped_token = escape(token_code or '-')
    escaped_summary = escape(summary_line)
    escaped_extra = ''.join(
        f'<p style="margin:8px 0;color:#cbd5e1;font-size:14px;">{escape(line)}</p>'
        for line in extra_lines[:-1]
    )
    track_cta = (
        f'<p style="margin:20px 0;"><a href="{escape(tracking_url)}" '
        'style="display:inline-block;padding:12px 20px;background:#3b82f6;color:#ffffff;'
        'text-decoration:none;border-radius:8px;font-weight:600;">Track Live Token</a></p>'
        if tracking_url
        else ''
    )
    html_body = (
        '<div style="font-family:Arial,sans-serif;background:#070b18;color:#f8fafc;'
        'padding:24px;border-radius:12px;max-width:540px;">'
        f'<div style="font-size:12px;letter-spacing:0.08em;color:#60a5fa;font-weight:700;">{escaped_biz}</div>'
        f'<h2 style="margin:8px 0 12px;font-size:20px;color:#ffffff;">{escaped_queue} &middot; Token {escaped_token}</h2>'
        f'<p style="margin:8px 0 14px;color:#e2e8f0;font-size:15px;line-height:1.5;">{escaped_summary}</p>'
        f'{escaped_extra}'
        f'{track_cta}'
        '<p style="margin-top:20px;font-size:12px;color:#64748b;">Wait Ko Bolo NO &mdash; Wait Less. Live More.</p>'
        '</div>'
    )
    return subject[:160], text_body, html_body


class NotificationService:
    """Central notification orchestration, consent enforcement, retries, and worker processing."""

    def get_capabilities(self) -> dict:
        email_provider = resolve_email_provider()
        sms_provider = resolve_sms_provider()
        email_enabled = email_provider.is_configured()
        sms_enabled = sms_provider.is_configured()
        delivery_enabled = email_enabled or sms_enabled
        async_worker = bool(getattr(settings, 'WKBN_NOTIFICATION_ASYNC_WORKER', False))

        if email_enabled and sms_enabled:
            msg = f'Email ({email_provider.provider_name}) and SMS ({sms_provider.provider_name}) delivery active.'
        elif email_enabled:
            msg = f'Email ({email_provider.provider_name}) active; SMS provider not configured.'
        elif sms_enabled:
            msg = f'SMS ({sms_provider.provider_name}) active; Email provider not configured.'
        else:
            msg = (
                'External SMS/Email delivery providers are not configured. '
                'In-app alerts and delivery audit records remain active; configure SMTP or SMS credentials to deliver externally.'
            )

        return {
            'delivery_enabled': delivery_enabled,
            'email_enabled': email_enabled,
            'sms_enabled': sms_enabled,
            'email_provider': email_provider.provider_name,
            'sms_provider': sms_provider.provider_name,
            'worker_mode': 'async_worker' if async_worker else 'inline_on_commit',
            'status_message': msg,
        }

    def get_or_create_org_settings(
        self, organization: Organization | None
    ) -> OrganizationNotificationSettings | None:
        if organization is None:
            return None
        org_settings, _ = OrganizationNotificationSettings.objects.get_or_create(
            organization=organization
        )
        return org_settings

    def get_or_create_token_preference(
        self, token: QueueToken
    ) -> CustomerNotificationPreference:
        pref, _ = CustomerNotificationPreference.objects.get_or_create(token=token)
        return pref

    def _is_event_enabled(
        self,
        org_settings: OrganizationNotificationSettings | None,
        channel: str,
        event_type: str,
    ) -> bool:
        if org_settings is None:
            return True
        if channel == NotificationEvent.Channel.EMAIL and not org_settings.email_enabled:
            return False
        if channel == NotificationEvent.Channel.SMS and not org_settings.sms_enabled:
            return False
        if channel == NotificationEvent.Channel.IN_APP and not org_settings.in_app_enabled:
            return False
        enabled_map = org_settings.enabled_events or {}
        configured_list = enabled_map.get(channel)
        if configured_list is None:
            return True
        accepted_names = EVENT_CHANNEL_ALIASES.get(event_type, {event_type})
        return any(name in configured_list for name in accepted_names)

    def _customer_consents_for_event(
        self,
        *,
        token: QueueToken,
        pref: CustomerNotificationPreference,
        channel: str,
        event_type: str,
    ) -> bool:
        if channel == NotificationEvent.Channel.EMAIL:
            if not pref.email_opt_in or not (token.customer_email or '').strip():
                return False
        elif channel == NotificationEvent.Channel.SMS:
            if not pref.sms_opt_in or not (token.customer_phone or '').strip():
                return False
        else:
            return False

        if event_type == NotificationEvent.EventType.APPROACHING_TURN:
            return bool(pref.approaching_turn_alerts)
        if event_type in (
            NotificationEvent.EventType.TOKEN_CALLED,
            NotificationEvent.EventType.TOKEN_RECALLED,
            NotificationEvent.EventType.SERVICE_STARTED,
        ):
            return bool(pref.token_called_alerts)
        return bool(pref.queue_status_updates)

    def _build_dedup_key(
        self,
        *,
        token: QueueToken | None,
        queue: Queue,
        event_type: str,
        channel: str,
        dedup_scope: str = '',
    ) -> str | None:
        if token is not None:
            if event_type in (
                NotificationEvent.EventType.QUEUE_JOINED,
                NotificationEvent.EventType.APPROACHING_TURN,
                NotificationEvent.EventType.TOKEN_COMPLETED,
                NotificationEvent.EventType.SERVICE_COMPLETED,
            ):
                return f'token:{token.pk}:{event_type}:{channel}'
            if event_type in (
                NotificationEvent.EventType.TOKEN_CALLED,
                NotificationEvent.EventType.TOKEN_RECALLED,
                NotificationEvent.EventType.TOKEN_SKIPPED,
                NotificationEvent.EventType.SERVICE_STARTED,
            ):
                return f'token:{token.pk}:{event_type}:call-{token.called_count}:{channel}'
            if dedup_scope:
                return f'token:{token.pk}:{event_type}:{dedup_scope}:{channel}'
            return None
        if dedup_scope:
            return f'queue:{queue.pk}:{event_type}:{dedup_scope}:{channel}'
        return None

    def _create_event_idempotent(self, **kwargs) -> tuple[NotificationEvent | None, bool]:
        dedup_key = kwargs.get('dedup_key')
        try:
            with transaction.atomic():
                event = NotificationEvent.objects.create(**kwargs)
                return event, True
        except IntegrityError:
            if dedup_key:
                existing = NotificationEvent.objects.filter(dedup_key=dedup_key).first()
                return existing, False
            raise

    def _org_recipient_users(self, organization: Organization | None) -> list:
        if organization is None:
            return []
        recipients = {}
        if organization.owner_id:
            recipients[organization.owner_id] = organization.owner
        staff_qs = StaffMember.objects.select_related('user').filter(
            organization=organization,
            is_active=True,
            user__isnull=False,
        )
        for staff in staff_qs:
            if staff.user_id:
                recipients[staff.user_id] = staff.user
        return list(recipients.values())

    def _create_in_app_notifications(
        self,
        *,
        organization: Organization | None,
        queue: Queue,
        token: QueueToken | None,
        event: NotificationEvent | None,
        event_type: str,
        category: str,
        title: str,
        message: str,
        action_tab: str = 'queues',
    ) -> list[InAppNotification]:
        if organization is None:
            return []
        org_settings = self.get_or_create_org_settings(organization)
        if not self._is_event_enabled(org_settings, NotificationEvent.Channel.IN_APP, event_type):
            return []

        created = []
        for user in self._org_recipient_users(organization):
            item = InAppNotification.objects.create(
                organization=organization,
                recipient=user,
                queue=queue,
                token=token,
                event=event,
                category=category,
                title=title[:140],
                message=message[:255],
                action_tab=action_tab,
            )
            created.append(item)
        return created

    def record_token_event(
        self,
        token: QueueToken,
        event_type: str,
        *,
        base_url: str | None = None,
        create_audit_if_no_channel: bool | None = None,
        notify_in_app: bool = True,
        dedup_scope: str = '',
    ) -> list[NotificationEvent]:
        """Record notification events with consent checks and commit-safe dispatch."""
        queue = token.queue
        organization = queue.organization
        org_settings = self.get_or_create_org_settings(organization)
        pref = self.get_or_create_token_preference(token)

        if create_audit_if_no_channel is None:
            create_audit_if_no_channel = event_type in AUDIT_FALLBACK_EVENTS

        subject, text_body, html_body = build_customer_message(
            token=token,
            queue=queue,
            event_type=event_type,
            base_url=base_url,
        )

        created_events: list[NotificationEvent] = []
        pending_event_ids: list[int] = []
        max_attempts = org_settings.max_retry_attempts if org_settings else 3

        for channel, provider in (
            (NotificationEvent.Channel.EMAIL, resolve_email_provider()),
            (NotificationEvent.Channel.SMS, resolve_sms_provider()),
        ):
            if not self._is_event_enabled(org_settings, channel, event_type):
                continue
            if not self._customer_consents_for_event(
                token=token,
                pref=pref,
                channel=channel,
                event_type=event_type,
            ):
                continue

            dedup_key = self._build_dedup_key(
                token=token,
                queue=queue,
                event_type=event_type,
                channel=channel,
                dedup_scope=dedup_scope,
            )
            configured = provider.is_configured()
            initial_status = (
                NotificationEvent.DeliveryStatus.PENDING
                if configured
                else NotificationEvent.DeliveryStatus.NOT_CONFIGURED
            )
            detail_msg = (
                f'Queued {channel.lower()} notification for delivery via {provider.provider_name}.'
                if configured
                else f'{channel} provider is not configured on backend; event saved for later retry.'
            )
            event, was_created = self._create_event_idempotent(
                organization=organization,
                queue=queue,
                token=token,
                event_type=event_type,
                channel=channel,
                delivery_status=initial_status,
                dedup_key=dedup_key,
                provider_name=provider.provider_name,
                subject=subject,
                message_preview=text_body.splitlines()[0][:255],
                detail_message=detail_msg[:255],
                max_attempts=max_attempts,
            )
            if event and was_created:
                created_events.append(event)
                if initial_status == NotificationEvent.DeliveryStatus.PENDING:
                    pending_event_ids.append(event.pk)

        if not created_events and create_audit_if_no_channel:
            email_provider = resolve_email_provider()
            sms_provider = resolve_sms_provider()
            dedup_key = self._build_dedup_key(
                token=token,
                queue=queue,
                event_type=event_type,
                channel=NotificationEvent.Channel.NONE,
                dedup_scope=dedup_scope,
            )
            if email_provider.is_configured() or sms_provider.is_configured():
                audit_status = NotificationEvent.DeliveryStatus.CANCELLED
                audit_detail = (
                    f'Recorded {event_type} for token {token.token_code}; '
                    'customer did not opt in to external Email/SMS notifications.'
                )
            else:
                audit_status = NotificationEvent.DeliveryStatus.NOT_CONFIGURED
                audit_detail = (
                    f'Recorded {event_type} for token {token.token_code}. '
                    'No real notification delivery provider is configured.'
                )
            audit_event, was_created = self._create_event_idempotent(
                organization=organization,
                queue=queue,
                token=token,
                event_type=event_type,
                channel=NotificationEvent.Channel.NONE,
                delivery_status=audit_status,
                dedup_key=dedup_key,
                provider_name='none',
                subject=subject,
                message_preview=text_body.splitlines()[0][:255],
                detail_message=audit_detail[:255],
                max_attempts=max_attempts,
            )
            if audit_event and was_created:
                created_events.append(audit_event)

        if notify_in_app and organization is not None:
            primary_event = created_events[0] if created_events else None
            in_app_title, in_app_msg = _build_in_app_copy(token=token, queue=queue, event_type=event_type)
            self._create_in_app_notifications(
                organization=organization,
                queue=queue,
                token=token,
                event=primary_event,
                event_type=event_type,
                category=InAppNotification.Category.TOKEN_EVENT,
                title=in_app_title,
                message=in_app_msg,
                action_tab='queues',
            )

        if pending_event_ids:
            self._schedule_post_commit_dispatch(pending_event_ids)

        return created_events

    def handle_queue_joined(self, token: QueueToken, *, base_url: str | None = None) -> list[NotificationEvent]:
        """Initialize token notification preferences cleanly and send opted-in join confirmation."""
        self.get_or_create_token_preference(token)
        return self.record_token_event(
            token,
            NotificationEvent.EventType.QUEUE_JOINED,
            base_url=base_url,
            create_audit_if_no_channel=False,
            notify_in_app=True,
        )

    def check_and_notify_approaching_turns(
        self, queue: Queue, *, base_url: str | None = None
    ) -> list[NotificationEvent]:
        """Notify waiting customers whose turn is approaching once per token without repeats."""
        org_settings = self.get_or_create_org_settings(queue.organization)
        threshold = org_settings.approaching_turn_threshold if org_settings else 2
        if threshold <= 0:
            return []

        waiting_tokens = list(
            queue.tokens.filter(status=QueueToken.Status.WAITING)
            .select_related('queue', 'queue__organization', 'queue__counter', 'served_by_counter')
            .order_by('token_number', 'joined_at', 'id')[:threshold]
        )
        emitted: list[NotificationEvent] = []
        for idx, waiting_tok in enumerate(waiting_tokens):
            already_in_app = InAppNotification.objects.filter(
                token=waiting_tok,
                event__event_type=NotificationEvent.EventType.APPROACHING_TURN,
            ).exists() or NotificationEvent.objects.filter(
                token=waiting_tok,
                event_type=NotificationEvent.EventType.APPROACHING_TURN,
            ).exists()
            events = self.record_token_event(
                waiting_tok,
                NotificationEvent.EventType.APPROACHING_TURN,
                base_url=base_url,
                create_audit_if_no_channel=False,
                notify_in_app=(idx == 0 and not already_in_app),
            )
            emitted.extend(events)
        return emitted

    def handle_queue_status_changed(
        self, queue: Queue, new_status: str, *, base_url: str | None = None
    ) -> list[NotificationEvent]:
        """Emit queue pause/resume alerts to org staff and opted-in waiting customers."""
        if new_status == Queue.Status.PAUSED:
            event_type = NotificationEvent.EventType.QUEUE_PAUSED
        elif new_status == Queue.Status.OPEN:
            event_type = NotificationEvent.EventType.QUEUE_RESUMED
        else:
            return []

        stamp = timezone.now().strftime('%Y%m%d%H%M%S%f')
        created: list[NotificationEvent] = []

        if queue.organization:
            action = 'paused' if event_type == NotificationEvent.EventType.QUEUE_PAUSED else 'resumed'
            self._create_in_app_notifications(
                organization=queue.organization,
                queue=queue,
                token=None,
                event=None,
                event_type=event_type,
                category=InAppNotification.Category.QUEUE_EVENT,
                title=f'{queue.name} {action}',
                message=f'Queue "{queue.name}" was {action}.',
                action_tab='queues',
            )

        waiting_tokens = queue.tokens.filter(
            status=QueueToken.Status.WAITING
        ).select_related('queue', 'queue__organization', 'queue__counter', 'served_by_counter')
        for tok in waiting_tokens:
            created.extend(
                self.record_token_event(
                    tok,
                    event_type,
                    base_url=base_url,
                    create_audit_if_no_channel=False,
                    notify_in_app=False,
                    dedup_scope=f'qstat-{stamp}',
                )
            )
        return created

    def _schedule_post_commit_dispatch(self, event_ids: list[int]) -> None:
        if getattr(settings, 'WKBN_NOTIFICATION_ASYNC_WORKER', False):
            return
        ids_copy = list(event_ids)
        transaction.on_commit(lambda: self.dispatch_events_inline(ids_copy))

    def dispatch_events_inline(self, event_ids: list[int]) -> list[NotificationEvent]:
        """Inline development delivery fallback executed only after DB commit."""
        results = []
        for event_id in event_ids:
            ev = self.dispatch_event(event_id)
            if ev is not None:
                results.append(ev)
        return results

    def recover_stale_processing_events(self, stale_seconds: int = 300) -> int:
        """Reset stale PROCESSING records crashed mid-flight to PENDING or FAILED."""
        cutoff = timezone.now() - timedelta(seconds=max(1, stale_seconds))
        stale_qs = NotificationEvent.objects.filter(
            delivery_status=NotificationEvent.DeliveryStatus.PROCESSING,
        ).filter(
            Q(processing_started_at__lte=cutoff)
            | Q(processing_started_at__isnull=True, last_attempt_at__lte=cutoff)
        )
        recovered = 0
        for ev in stale_qs:
            if ev.attempt_count >= ev.max_attempts:
                ev.delivery_status = NotificationEvent.DeliveryStatus.FAILED
                ev.next_retry_at = None
                ev.failure_reason = 'Worker processing timed out after max attempts.'
                ev.processing_started_at = None
                ev.save(
                    update_fields=[
                        'delivery_status',
                        'next_retry_at',
                        'failure_reason',
                        'processing_started_at',
                    ]
                )
            else:
                ev.delivery_status = NotificationEvent.DeliveryStatus.PENDING
                ev.next_retry_at = timezone.now()
                ev.processing_started_at = None
                ev.save(
                    update_fields=[
                        'delivery_status',
                        'next_retry_at',
                        'processing_started_at',
                    ]
                )
            recovered += 1
        return recovered

    def _claim_event_for_processing(self, event_id: int) -> NotificationEvent | None:
        """Atomically claim a pending/retryable event so duplicate workers cannot double-send."""
        now = timezone.now()
        claimed = NotificationEvent.objects.filter(
            pk=event_id,
            delivery_status__in=[
                NotificationEvent.DeliveryStatus.PENDING,
                NotificationEvent.DeliveryStatus.FAILED,
            ],
            attempt_count__lt=F('max_attempts'),
        ).filter(
            Q(next_retry_at__isnull=True) | Q(next_retry_at__lte=now)
        ).update(
            delivery_status=NotificationEvent.DeliveryStatus.PROCESSING,
            processing_started_at=now,
            last_attempt_at=now,
            attempt_count=F('attempt_count') + 1,
        )
        if claimed != 1:
            return None
        return (
            NotificationEvent.objects.select_related(
                'queue',
                'queue__organization',
                'queue__counter',
                'token',
                'token__served_by_counter',
            )
            .filter(pk=event_id)
            .first()
        )

    def dispatch_event(self, event_id: int, *, base_url: str | None = None) -> NotificationEvent | None:
        """Claim and execute a single NotificationEvent through its configured provider."""
        event = self._claim_event_for_processing(event_id)
        if event is None:
            return None

        if event.channel == NotificationEvent.Channel.NONE:
            event.delivery_status = NotificationEvent.DeliveryStatus.NOT_CONFIGURED
            event.processing_started_at = None
            event.save(update_fields=['delivery_status', 'processing_started_at'])
            return event

        token = event.token
        if token is None:
            event.delivery_status = NotificationEvent.DeliveryStatus.CANCELLED
            event.failure_reason = 'Associated queue token is no longer present.'
            event.processing_started_at = None
            event.save(
                update_fields=['delivery_status', 'failure_reason', 'processing_started_at']
            )
            return event

        pref = self.get_or_create_token_preference(token)
        if not self._customer_consents_for_event(
            token=token,
            pref=pref,
            channel=event.channel,
            event_type=event.event_type,
        ):
            event.delivery_status = NotificationEvent.DeliveryStatus.CANCELLED
            event.detail_message = 'Skipped: customer opted out or missing destination.'
            event.failure_reason = ''
            event.next_retry_at = None
            event.processing_started_at = None
            event.save(
                update_fields=[
                    'delivery_status',
                    'detail_message',
                    'failure_reason',
                    'next_retry_at',
                    'processing_started_at',
                ]
            )
            return event

        if event.channel == NotificationEvent.Channel.EMAIL:
            provider = resolve_email_provider()
            destination = (token.customer_email or '').strip()
        elif event.channel == NotificationEvent.Channel.SMS:
            provider = resolve_sms_provider()
            destination = (token.customer_phone or '').strip()
        else:
            event.delivery_status = NotificationEvent.DeliveryStatus.CANCELLED
            event.processing_started_at = None
            event.save(update_fields=['delivery_status', 'processing_started_at'])
            return event

        subject, text_body, html_body = build_customer_message(
            token=token,
            queue=event.queue,
            event_type=event.event_type,
            base_url=base_url,
        )

        result = provider.send(
            destination=destination,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
        )

        event.provider_name = result.provider_name
        event.provider_message_id = result.provider_message_id
        event.detail_message = result.detail_message[:255]
        event.failure_reason = result.failure_reason[:255]
        event.processing_started_at = None

        if result.delivery_status == NotificationEvent.DeliveryStatus.FAILED:
            event.delivery_status = NotificationEvent.DeliveryStatus.FAILED
            if event.attempt_count < event.max_attempts:
                org_settings = self.get_or_create_org_settings(event.organization)
                base_backoff = org_settings.retry_backoff_seconds if org_settings else 60
                delay = min(3600, max(1, base_backoff) * (2 ** max(0, event.attempt_count - 1)))
                event.next_retry_at = timezone.now() + timedelta(seconds=delay)
            else:
                event.next_retry_at = None
                if event.organization:
                    self._create_in_app_notifications(
                        organization=event.organization,
                        queue=event.queue,
                        token=event.token,
                        event=event,
                        event_type=event.event_type,
                        category=InAppNotification.Category.DELIVERY_ALERT,
                        title=f'{event.channel} delivery failed permanently ({token.token_code})',
                        message=result.failure_reason[:255] or 'Max delivery attempts reached.',
                        action_tab='notifications',
                    )
        else:
            event.delivery_status = result.delivery_status
            event.next_retry_at = None

        event.save(
            update_fields=[
                'delivery_status',
                'provider_name',
                'provider_message_id',
                'detail_message',
                'failure_reason',
                'next_retry_at',
                'processing_started_at',
            ]
        )
        return event

    def retry_event(self, event: NotificationEvent, *, base_url: str | None = None) -> tuple[bool, str, NotificationEvent]:
        """Safely retry an eligible failed or previously unconfigured notification event."""
        if event.delivery_status in (
            NotificationEvent.DeliveryStatus.SENT,
            NotificationEvent.DeliveryStatus.DELIVERED,
            NotificationEvent.DeliveryStatus.CANCELLED,
            NotificationEvent.DeliveryStatus.PROCESSING,
        ):
            return False, f'Event in {event.delivery_status} state cannot be retried.', event

        if event.channel == NotificationEvent.Channel.NONE:
            return False, 'Audit-only event has no Email or SMS delivery channel.', event

        provider = (
            resolve_email_provider()
            if event.channel == NotificationEvent.Channel.EMAIL
            else resolve_sms_provider()
        )
        if not provider.is_configured():
            return (
                False,
                f'{event.channel} provider is still not configured on backend.',
                event,
            )

        if event.attempt_count >= event.max_attempts:
            return (
                False,
                f'Maximum retry attempts ({event.max_attempts}) reached for this notification.',
                event,
            )

        NotificationEvent.objects.filter(pk=event.pk).update(
            delivery_status=NotificationEvent.DeliveryStatus.PENDING,
            next_retry_at=None,
        )
        if getattr(settings, 'WKBN_NOTIFICATION_ASYNC_WORKER', False):
            event.refresh_from_db()
            return True, 'Notification re-queued for background worker delivery.', event

        dispatched = self.dispatch_event(event.pk, base_url=base_url)
        event.refresh_from_db()
        return True, f'Retry executed ({event.delivery_status}).', dispatched or event

    def process_pending_events(self, *, limit: int = 50, stale_seconds: int = 300) -> dict:
        """Process pending and retry-eligible failed notifications once (worker pass)."""
        recovered = self.recover_stale_processing_events(stale_seconds=stale_seconds)
        now = timezone.now()
        candidate_ids = list(
            NotificationEvent.objects.filter(
                delivery_status__in=[
                    NotificationEvent.DeliveryStatus.PENDING,
                    NotificationEvent.DeliveryStatus.FAILED,
                ],
                channel__in=[
                    NotificationEvent.Channel.EMAIL,
                    NotificationEvent.Channel.SMS,
                ],
                attempt_count__lt=F('max_attempts'),
            )
            .filter(Q(next_retry_at__isnull=True) | Q(next_retry_at__lte=now))
            .order_by('created_at', 'id')
            .values_list('id', flat=True)[:limit]
        )
        processed = 0
        sent_or_delivered = 0
        failed = 0
        for ev_id in candidate_ids:
            updated = self.dispatch_event(ev_id)
            if updated is not None:
                processed += 1
                if updated.delivery_status in (
                    NotificationEvent.DeliveryStatus.SENT,
                    NotificationEvent.DeliveryStatus.DELIVERED,
                ):
                    sent_or_delivered += 1
                elif updated.delivery_status == NotificationEvent.DeliveryStatus.FAILED:
                    failed += 1
        return {
            'recovered_stale': recovered,
            'processed': processed,
            'sent_or_delivered': sent_or_delivered,
            'failed': failed,
        }


def _build_in_app_copy(
    *, token: QueueToken, queue: Queue, event_type: str
) -> tuple[str, str]:
    counter_name = (
        token.served_by_counter.name
        if token.served_by_counter
        else (queue.counter.name if queue.counter else 'Counter')
    )
    copy_map = {
        NotificationEvent.EventType.QUEUE_JOINED: (
            f'New join: {token.token_code}',
            f'{token.customer_name} joined {queue.name}.',
        ),
        NotificationEvent.EventType.APPROACHING_TURN: (
            f'Approaching turn: {token.token_code}',
            f'Token {token.token_code} is nearly due in {queue.name}.',
        ),
        NotificationEvent.EventType.TOKEN_CALLED: (
            f'Called {token.token_code}',
            f'Serving {token.token_code} at {counter_name} ({queue.name}).',
        ),
        NotificationEvent.EventType.SERVICE_STARTED: (
            f'Service started: {token.token_code}',
            f'{token.token_code} service started at {counter_name}.',
        ),
        NotificationEvent.EventType.TOKEN_RECALLED: (
            f'Recalled {token.token_code}',
            f'Recalled {token.token_code} to {counter_name} ({queue.name}).',
        ),
        NotificationEvent.EventType.TOKEN_SKIPPED: (
            f'Skipped {token.token_code}',
            f'Token {token.token_code} in {queue.name} was skipped.',
        ),
        NotificationEvent.EventType.TOKEN_COMPLETED: (
            f'Completed {token.token_code}',
            f'Service finished for {token.token_code} in {queue.name}.',
        ),
        NotificationEvent.EventType.SERVICE_COMPLETED: (
            f'Completed {token.token_code}',
            f'Service finished for {token.token_code} in {queue.name}.',
        ),
    }
    return copy_map.get(
        event_type,
        (f'Update: {token.token_code}', f'{event_type} for {token.token_code}.'),
    )


notification_service = NotificationService()
