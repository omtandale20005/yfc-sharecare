from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from .validators import validate_donation_image


class Category(models.Model):
    """Categories for donated and requested community items."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    description = models.TextField(blank=True)
    icon_key = models.CharField(
        max_length=40,
        default='box',
        help_text='Icon identifier used by templates (e.g. book, shirt, toy, cpu, sofa, trophy, home, box).',
    )
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'name']
        verbose_name_plural = 'Categories'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Donation(models.Model):
    """An item donated by a registered community member."""

    class Condition(models.TextChoices):
        NEW = 'new', 'New'
        LIKE_NEW = 'like_new', 'Like New'
        GOOD = 'good', 'Good'
        USABLE = 'usable', 'Usable'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending Approval'
        APPROVED = 'approved', 'Approved'
        AVAILABLE = 'available', 'Available'
        MATCHED = 'matched', 'Matched'
        COLLECTION_SCHEDULED = 'collection_scheduled', 'Collection Scheduled'
        COLLECTED = 'collected', 'Collected'
        READY_FOR_DISTRIBUTION = 'ready_for_distribution', 'Ready for Distribution'
        DISTRIBUTED = 'distributed', 'Distributed'
        COMPLETED = 'completed', 'Completed'
        REJECTED = 'rejected', 'Rejected'
        CANCELLED = 'cancelled', 'Cancelled'
        WITHDRAWN = 'withdrawn', 'Withdrawn'

    PUBLIC_AVAILABLE_STATUSES = (Status.APPROVED, Status.AVAILABLE)
    DISTRIBUTED_STATUSES = (Status.DISTRIBUTED, Status.COMPLETED)
    PUBLIC_VISIBLE_STATUSES = (Status.APPROVED, Status.AVAILABLE, Status.DISTRIBUTED, Status.COMPLETED)

    donor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='donations',
    )
    title = models.CharField(max_length=180)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name='donations',
    )
    description = models.TextField(max_length=2000)
    image = models.ImageField(
        upload_to='donations/%Y/%m/',
        validators=[validate_donation_image],
        help_text='Upload a clear JPG, JPEG, PNG, or WEBP photo (max 5 MB).',
    )
    condition = models.CharField(
        max_length=20,
        choices=Condition.choices,
        default=Condition.GOOD,
    )
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(1000)],
    )
    city = models.CharField(max_length=100)
    additional_info = models.TextField(
        max_length=1000,
        blank=True,
        help_text='Optional pickup timing notes or usage details. Avoid sharing personal phone numbers here.',
    )
    keywords = models.CharField(
        max_length=255,
        blank=True,
        help_text='Optional comma-separated search keywords (editable if suggested by AI).',
    )
    ai_assisted = models.BooleanField(
        default=False,
        help_text='Indicates whether the donor used AI suggestions while drafting this listing.',
    )
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    admin_notes = models.TextField(blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['category', 'status']),
            models.Index(fields=['city', 'status']),
        ]

    def __str__(self):
        return f'{self.title} ({self.get_status_display()})'

    def get_absolute_url(self):
        return reverse('donations:detail', kwargs={'pk': self.pk})

    @property
    def is_available(self):
        return self.status in self.PUBLIC_AVAILABLE_STATUSES

    @property
    def can_donor_modify(self):
        return self.status == self.Status.PENDING

    def set_status(self, new_status, changed_by=None, note=''):
        """Transition donation status and record timestamped history."""
        prev = self.status
        self.status = new_status
        now = timezone.now()
        if new_status in (self.Status.APPROVED, self.Status.AVAILABLE) and self.approved_at is None:
            self.approved_at = now
        if new_status in self.DISTRIBUTED_STATUSES and self.completed_at is None:
            if self.approved_at is None:
                self.approved_at = now
            self.completed_at = now
        self.save()
        DonationStatusHistory.objects.create(
            donation=self,
            previous_status=prev,
            new_status=new_status,
            note=note,
            changed_by=changed_by,
        )

    def save(self, *args, **kwargs):
        now = timezone.now()
        if self.status in (self.Status.APPROVED, self.Status.AVAILABLE) and self.approved_at is None:
            self.approved_at = now
        if self.status in self.DISTRIBUTED_STATUSES and self.completed_at is None:
            if self.approved_at is None:
                self.approved_at = now
            self.completed_at = now
        super().save(*args, **kwargs)


class DonationStatusHistory(models.Model):
    """Timestamped log of every status transition for a donation."""

    donation = models.ForeignKey(
        Donation,
        on_delete=models.CASCADE,
        related_name='status_history',
    )
    previous_status = models.CharField(max_length=32, blank=True)
    new_status = models.CharField(max_length=32, choices=Donation.Status.choices)
    note = models.TextField(blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='donation_status_changes',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Donation Status History'
        verbose_name_plural = 'Donation Status History'

    def __str__(self):
        return f'{self.donation.title}: {self.previous_status or "new"} → {self.new_status}'
