from django.urls import path

from . import views

app_name = 'core'

urlpatterns = [
    path('', views.home_view, name='home'),
    path('how-it-works/', views.how_it_works_view, name='how_it_works'),
    path('about/', views.about_view, name='about'),
    path('impact/', views.impact_dashboard_view, name='impact'),
    path('contact/', views.contact_view, name='contact'),
    path('manifest.webmanifest', views.manifest_view, name='manifest'),
    path('sw.js', views.service_worker_view, name='sw'),
    path('offline/', views.offline_view, name='offline'),
]
