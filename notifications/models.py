from django.conf import settings
from django.db import models


class Notification(models.Model):
    """In-app website notifications for donors, recipients, and volunteers."""

    class Type(models.TextChoices):
        DONATION = 'donation', 'Donation'
        REQUEST = 'request', 'Request'
        MATCH = 'match', 'Match'
        VERIFICATION = 'verification', 'Verification'
        DISTRIBUTION = 'distribution', 'Distribution'
        VOLUNTEER = 'volunteer', 'Volunteer'
        SYSTEM = 'system', 'System'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    notification_type = models.CharField(
        max_length=20,
        choices=Type.choices,
        default=Type.SYSTEM,
        db_index=True,
    )
    title = models.CharField(max_length=180)
    message = models.TextField(max_length=1000)
    link_url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    email_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at']),
        ]

    def __str__(self):
        return f'[{self.get_notification_type_display()}] {self.title} → {self.recipient.username}'
