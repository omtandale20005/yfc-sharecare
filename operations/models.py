from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

from donations.models import Donation
from requests_app.models import ItemRequest

vol_phone_validator = RegexValidator(
    regex=r'^[0-9+\-\s()]{8,20}$',
    message='Please enter a valid phone number.',
)


class VolunteerProfile(models.Model):
    """Volunteer registration and assignment profile for foundation operations."""

    class Role(models.TextChoices):
        COLLECTOR = 'collector', 'Collection Volunteer'
        DISTRIBUTOR = 'distributor', 'Distribution Volunteer'
        COORDINATOR = 'coordinator', 'Field Coordinator'
        REVIEWER = 'reviewer', 'Donation Reviewer'
        GENERAL = 'general', 'General Volunteer'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending Approval'
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'
        REJECTED = 'rejected', 'Rejected'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='volunteer_profile',
    )
    full_name = models.CharField(max_length=150)
    phone_number = models.CharField(max_length=20, validators=[vol_phone_validator])
    city = models.CharField(max_length=100, default='Solapur')
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.GENERAL)
    availability_notes = models.TextField(blank=True, help_text='Days/hours you can usually volunteer.')
    skills_notes = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    admin_notes = models.TextField(blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Volunteer Profile'
        verbose_name_plural = 'Volunteers'

    def __str__(self):
        return f'{self.full_name} — {self.get_role_display()} ({self.get_status_display()})'

    def save(self, *args, **kwargs):
        if self.status == self.Status.ACTIVE and self.approved_at is None:
            self.approved_at = timezone.now()
        super().save(*args, **kwargs)


class DistributionRecord(models.Model):
    """Tracks collection, volunteer assignment, distribution schedule, and handover confirmation."""

    class Status(models.TextChoices):
        SCHEDULED = 'scheduled', 'Collection Scheduled'
        COLLECTION_IN_PROGRESS = 'collection_in_progress', 'Collection In Progress'
        COLLECTED = 'collected', 'Collected'
        READY = 'ready', 'Ready for Distribution'
        OUT_FOR_DISTRIBUTION = 'out_for_distribution', 'Distribution Scheduled'
        HANDOVER_PENDING = 'handover_pending', 'Handover Pending Confirmation'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    donation = models.ForeignKey(
        Donation,
        on_delete=models.CASCADE,
        related_name='distributions',
    )
    item_request = models.ForeignKey(
        ItemRequest,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='distributions',
    )
    assigned_volunteer = models.ForeignKey(
        VolunteerProfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_distributions',
    )
    collection_date = models.DateField(null=True, blank=True)
    distribution_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.SCHEDULED,
        db_index=True,
    )
    handover_confirmed_by_admin = models.BooleanField(default=False)
    handover_confirmed_at = models.DateTimeField(null=True, blank=True)
    admin_notes = models.TextField(blank=True, help_text='Internal notes. Never shown publicly.')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_distributions',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Distribution Record'
        verbose_name_plural = 'Collection & Distribution Records'

    def __str__(self):
        return f'Dist #{self.pk} — {self.donation.title} ({self.get_status_display()})'


class VolunteerTask(models.Model):
    """Specific collection/distribution/verification task assigned to an active volunteer."""

    class TaskType(models.TextChoices):
        COLLECTION = 'collection', 'Collection'
        DISTRIBUTION = 'distribution', 'Distribution'
        VERIFICATION = 'verification', 'Verification Support'
        OTHER = 'other', 'Other'

    class Status(models.TextChoices):
        ASSIGNED = 'assigned', 'Assigned'
        IN_PROGRESS = 'in_progress', 'In Progress'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    volunteer = models.ForeignKey(
        VolunteerProfile,
        on_delete=models.CASCADE,
        related_name='tasks',
    )
    distribution = models.ForeignKey(
        DistributionRecord,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='volunteer_tasks',
    )
    task_type = models.CharField(max_length=20, choices=TaskType.choices, default=TaskType.COLLECTION)
    title = models.CharField(max_length=180)
    instructions = models.TextField(blank=True)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ASSIGNED, db_index=True)
    completion_notes = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Volunteer Task'
        verbose_name_plural = 'Volunteer Tasks'

    def __str__(self):
        return f'{self.title} ({self.volunteer.full_name})'


class AuditLog(models.Model):
    """Operational audit log for administrative actions."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    action = models.CharField(max_length=80)
    target_model = models.CharField(max_length=80)
    target_id = models.CharField(max_length=40, blank=True)
    summary = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Audit Log Entry'
        verbose_name_plural = 'Audit History'

    def __str__(self):
        return f'{self.action} on {self.target_model}#{self.target_id}'
