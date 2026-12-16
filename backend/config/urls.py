"""
URL configuration for Wait Ko Bolo NO (WKBN) backend.
"""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('core.urls')),
]
