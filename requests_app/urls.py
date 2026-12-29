from django.urls import path

from . import views

app_name = 'requests_app'

urlpatterns = [
    path('new/', views.request_create_view, name='create'),
    path('item/<int:donation_id>/', views.request_create_view, name='create_for_donation'),
    path('<int:pk>/matches/', views.request_matches_view, name='matches'),
    path('<int:pk>/cancel/', views.request_cancel_view, name='cancel'),
]
