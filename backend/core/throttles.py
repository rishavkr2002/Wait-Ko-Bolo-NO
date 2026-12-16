"""Rate-limiting throttles for public, authentication, and operational endpoints."""

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class AuthRegisterRateThrottle(AnonRateThrottle):
    """Protect registration against automated account spam."""

    scope = 'auth_register'


class AuthLoginRateThrottle(AnonRateThrottle):
    """Protect login against brute-force and credential stuffing attacks."""

    scope = 'auth_login'


class PublicJoinRateThrottle(AnonRateThrottle):
    """Protect public queue join endpoint against rapid automated abuse."""

    scope = 'public_join'


class PublicTrackRateThrottle(AnonRateThrottle):
    """Allow periodic polling while bounding abusive anonymous traffic."""

    scope = 'public_track'


class PublicPreferencesWriteThrottle(AnonRateThrottle):
    """Throttle public customer preference mutations strictly than read polling."""

    scope = 'public_preferences'


class NotificationRetryThrottle(UserRateThrottle):
    """Prevent rapid manual notification retry bursts."""

    scope = 'notification_retry'


class SensitiveWriteThrottle(UserRateThrottle):
    """Rate-limit sensitive organization, staff, and configuration writes."""

    scope = 'sensitive_write'
