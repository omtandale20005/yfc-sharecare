from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

phone_validator = RegexValidator(
    regex=r'^[0-9+\-\s()]{8,20}$',
    message='Please enter a valid phone number (8 to 20 digits/characters).',
)


class UserProfile(models.Model):
    """Extended profile details and foundation verification state for users."""

    class VerificationStatus(models.TextChoices):
        NOT_VERIFIED = 'not_verified', 'Not Verified'
        PENDING = 'pending', 'Pending Verification'
        VERIFIED = 'verified', 'Verified'
        REJECTED = 'rejected', 'Rejected'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    full_name = models.CharField(max_length=150)
    phone_number = models.CharField(max_length=20, validators=[phone_validator])
    city = models.CharField(max_length=100, default='Solapur')
    address = models.TextField(blank=True, help_text='Optional. Never shown publicly.')

    # Phase 3: Foundation Verification Workflow (internal notes/docs never public)
    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.NOT_VERIFIED,
        db_index=True,
    )
    verification_notes = models.TextField(
        blank=True,
        help_text='Internal administrative notes. Never displayed publicly.',
    )
    verification_submitted_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'

    def __str__(self):
        return f'{self.full_name} ({self.user.email or self.user.username})'

    @property
    def is_verified(self):
        return self.verification_status == self.VerificationStatus.VERIFIED

    def save(self, *args, **kwargs):
        if self.verification_status == self.VerificationStatus.VERIFIED and self.verified_at is None:
            self.verified_at = timezone.now()
        super().save(*args, **kwargs)


class VerificationLog(models.Model):
    """Timestamped audit history of foundation account verification decisions."""

    profile = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name='verification_logs',
    )
    previous_status = models.CharField(
        max_length=20,
        choices=UserProfile.VerificationStatus.choices,
        default=UserProfile.VerificationStatus.NOT_VERIFIED,
    )
    new_status = models.CharField(
        max_length=20,
        choices=UserProfile.VerificationStatus.choices,
    )
    notes = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='verification_reviews',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Verification History Entry'
        verbose_name_plural = 'Verification History'

    def __str__(self):
        return f'{self.profile.full_name}: {self.previous_status} → {self.new_status}'
