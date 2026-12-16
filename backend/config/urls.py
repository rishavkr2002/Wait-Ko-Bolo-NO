"""
URL configuration for Wait Ko Bolo NO (WKBN) backend.
"""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve


def safe_media_serve(request, path):
    """Serve local uploaded media with nosniff and sandbox CSP for SVGs."""
    response = serve(request, path, document_root=settings.MEDIA_ROOT)
    response['X-Content-Type-Options'] = 'nosniff'
    if path.lower().endswith('.svg'):
        response['Content-Security-Policy'] = "default-src 'none'; style-src 'unsafe-inline'"
    return response


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('core.urls')),
]

if getattr(settings, 'WKBN_SERVE_MEDIA_DIRECTLY', settings.DEBUG):
    media_prefix = settings.MEDIA_URL.lstrip('/')
    urlpatterns += [
        re_path(rf'^{media_prefix}(?P<path>.*)$', safe_media_serve),
    ]
