from django.urls import path

from . import views

app_name = 'donations'

urlpatterns = [
    path('', views.explore_donations_view, name='explore'),
    path('donate/', views.donate_create_view, name='donate'),
    path('<int:pk>/', views.donation_detail_view, name='detail'),
    path('<int:pk>/edit/', views.donation_edit_view, name='edit'),
    path('<int:pk>/withdraw/', views.donation_withdraw_view, name='withdraw'),
]
