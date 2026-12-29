from django.conf import settings


def site_context(request):
    """Global branding, contact placeholders, and unread notification badge."""
    unread_count = 0
    if request.user.is_authenticated:
        try:
            from notifications.models import Notification
            unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
        except Exception:
            unread_count = 0

    return {
        'SITE_NAME': 'YFC ShareCare',
        'FOUNDATION_NAME': 'Youth For Change Foundation',
        'SITE_TAGLINE': "Give What You Don't Need. Get What You Truly Need.",
        'SITE_LOCATION': 'Solapur, Maharashtra, India',
        'FOUNDATION_EMAIL': getattr(settings, 'FOUNDATION_CONTACT_EMAIL', ''),
        'FOUNDATION_PHONE': getattr(settings, 'FOUNDATION_CONTACT_PHONE', ''),
        'FOUNDATION_ADDRESS': getattr(settings, 'FOUNDATION_OFFICE_ADDRESS', ''),
        'UNREAD_NOTIFICATIONS_COUNT': unread_count,
    }
