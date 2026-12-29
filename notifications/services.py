import logging

from django.conf import settings
from django.core.mail import send_mail

from .models import Notification

logger = logging.getLogger('yfc_sharecare.notifications')


def send_optional_whatsapp(phone_number, message):
    """Optional WhatsApp notification hook (disabled by default; kept separate)."""
    if not getattr(settings, 'WHATSAPP_NOTIFICATIONS_ENABLED', False):
        return False
    logger.info('WhatsApp notification hook invoked (configure provider credentials to send live).')
    return False


def notify_user(
    recipient,
    title,
    message,
    notification_type=Notification.Type.SYSTEM,
    link_url='',
    send_email=True,
):
    """Create a dashboard notification and optionally dispatch a configurable SMTP email."""
    if recipient is None:
        return None

    notif = Notification.objects.create(
        recipient=recipient,
        notification_type=notification_type,
        title=title[:180],
        message=message[:1000],
        link_url=link_url[:255],
    )

    if (
        send_email
        and getattr(settings, 'EMAIL_NOTIFICATIONS_ENABLED', False)
        and getattr(recipient, 'email', '')
    ):
        try:
            send_mail(
                subject=f'[YFC ShareCare] {title}',
                message=f'{message}\n\n— Youth For Change Foundation, Solapur',
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@yfcsharecare.local'),
                recipient_list=[recipient.email],
                fail_silently=True,
            )
            notif.email_sent = True
            notif.save(update_fields=['email_sent'])
        except Exception as exc:
            logger.warning('Failed to send email notification for notif=%s: %s', notif.pk, exc)

    return notif
