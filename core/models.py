from django.core.validators import RegexValidator
from django.db import models

contact_phone_validator = RegexValidator(
    regex=r'^[0-9+\-\s()]{8,20}$',
    message='Please enter a valid phone number.',
)


class ContactMessage(models.Model):
    """Stores messages submitted via the Contact Us page."""

    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True, validators=[contact_phone_validator])
    subject = models.CharField(max_length=180)
    message = models.TextField(max_length=2500)
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Contact Message'
        verbose_name_plural = 'Contact Messages'

    def __str__(self):
        return f'{self.subject} ({self.name})'
