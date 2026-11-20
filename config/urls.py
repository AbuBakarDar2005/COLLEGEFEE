"""
URL configuration for Govt. Islamia Graduate College Fee Management System.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

# Custom admin site title
admin.site.site_header = "Govt. Islamia Graduate College - BS Fee Management"
admin.site.site_title = "Islamia BS Fee Portal"
admin.site.index_title = "Fee Management System Administration"

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('core.urls', namespace='core')),
    path('fees/', include('fees.urls', namespace='fees')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

handler403 = 'core.views.custom_permission_denied_view'
handler404 = 'core.views.custom_not_found_view'
handler500 = 'core.views.custom_server_error_view'
