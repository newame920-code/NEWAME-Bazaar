"""Root URL configuration for NEWAME Bazaar."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("dashboard/", include("store.urls_dashboard")),
    path("", include("store.urls")),
]

# Serve uploaded media files locally (and when using local disk storage)
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
