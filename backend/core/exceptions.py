"""Custom DRF exception handling and structured safe error logging for WKBN."""

from __future__ import annotations

import logging

from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger('core.api')


def wkbn_exception_handler(exc, context):
    """Delegate known DRF/Django errors cleanly and mask unhandled 500 tracebacks."""
    response = exception_handler(exc, context)
    view = context.get('view')
    request = context.get('request')
    view_name = view.__class__.__name__ if view is not None else 'UnknownView'
    method = request.method if request is not None else '?'
    path = request.path if request is not None else '?'

    if response is not None:
        if response.status_code >= 500:
            logger.error(
                'API error status=%s view=%s method=%s path=%s',
                response.status_code,
                view_name,
                method,
                path,
            )
        elif response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            logger.warning(
                'Rate limit exceeded view=%s method=%s path=%s',
                view_name,
                method,
                path,
            )
        return response

    # Unhandled server exception: log traceback server-side, never leak internals to client
    logger.exception(
        'Unhandled exception in view=%s method=%s path=%s',
        view_name,
        method,
        path,
    )
    if settings.DEBUG:
        return None
    return Response(
        {'detail': 'An unexpected server error occurred. Please try again shortly.'},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
