from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from ai_services import views as ai_views
from operations import views as ops_views

# Admin branding
admin.site.site_header = 'YFC ShareCare Administration'
admin.site.site_title = 'YFC ShareCare Admin'
admin.site.index_title = 'Youth For Change Foundation — Solapur'

urlpatterns = [
    path('i18n/', include('django.conf.urls.i18n')),
    path(
        'admin/foundation-dashboard/',
        admin.site.admin_view(ai_views.foundation_admin_dashboard_view),
        name='foundation_admin_dashboard',
    ),
    path(
        'admin/foundation-dashboard/refresh-matches/',
        admin.site.admin_view(ai_views.refresh_matches_view),
        name='foundation_refresh_matches',
    ),
    path(
        'admin/foundation-dashboard/export/donations.csv',
        admin.site.admin_view(ops_views.export_donations_csv),
        name='export_donations_csv',
    ),
    path(
        'admin/foundation-dashboard/export/requests.csv',
        admin.site.admin_view(ops_views.export_requests_csv),
        name='export_requests_csv',
    ),
    path(
        'admin/foundation-dashboard/export/distributions.csv',
        admin.site.admin_view(ops_views.export_distributions_csv),
        name='export_distributions_csv',
    ),
    path('admin/', admin.site.urls),
    path('', include('core.urls')),
    path('accounts/', include('accounts.urls')),
    path('donations/', include('donations.urls')),
    path('requests/', include('requests_app.urls')),
    path('ai/', include('ai_services.urls')),
    path('notifications/', include('notifications.urls')),
    path('operations/', include('operations.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
