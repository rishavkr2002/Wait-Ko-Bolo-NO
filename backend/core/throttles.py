"""Rate-limiting throttles for public customer endpoints."""

from rest_framework.throttling import AnonRateThrottle


class PublicJoinRateThrottle(AnonRateThrottle):
    """Protect public queue join endpoint against rapid automated abuse."""

    scope = 'public_join'


class PublicTrackRateThrottle(AnonRateThrottle):
    """Allow periodic polling while bounding abusive anonymous traffic."""

    scope = 'public_track'
