from django.urls import path

from . import views

app_name = 'ai_services'

urlpatterns = [
    path('analyze-image/', views.analyze_image_api, name='analyze_image'),
    path('request-assistant/', views.request_assistant_api, name='request_assistant'),
    path('chat/', views.sharecare_chat_api, name='chat'),
]
