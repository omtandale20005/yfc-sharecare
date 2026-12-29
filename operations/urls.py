from django.urls import path

from . import views

app_name = 'operations'

urlpatterns = [
    path('volunteer/register/', views.volunteer_register_view, name='volunteer_register'),
    path('volunteer/dashboard/', views.volunteer_dashboard_view, name='volunteer_dashboard'),
    path('volunteer/tasks/<int:pk>/update/', views.volunteer_task_update_view, name='volunteer_task_update'),
]
