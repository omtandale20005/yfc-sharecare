from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from donations.models import Category, Donation


class ItemRequest(models.Model):
    """A community request for a specific donated item or a general needed item."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending Review'
        UNDER_REVIEW = 'under_review', 'Under Review'
        APPROVED = 'approved', 'Approved'
        MATCHING_FOUND = 'matching_found', 'Matching Found'
        SCHEDULED = 'scheduled', 'Collection/Distribution Scheduled'
        COMPLETED = 'completed', 'Completed'
        FULFILLED = 'fulfilled', 'Fulfilled'
        REJECTED = 'rejected', 'Rejected'
        CANCELLED = 'cancelled', 'Cancelled'

    ACTIVE_STATUSES = (
        Status.PENDING,
        Status.UNDER_REVIEW,
        Status.APPROVED,
        Status.MATCHING_FOUND,
        Status.SCHEDULED,
    )
    COMPLETED_STATUSES = (
        Status.COMPLETED,
        Status.FULFILLED,
    )

    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='item_requests',
    )
    donation = models.ForeignKey(
        Donation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='item_requests',
        help_text='Linked approved donation if requested directly from an item listing.',
    )
    requested_item = models.CharField(max_length=180)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name='item_requests',
    )
    reason = models.TextField(
        max_length=1500,
        help_text='Briefly explain why you or your family/group genuinely need this item.',
    )
    quantity_required = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(500)],
    )
    city = models.CharField(max_length=100)
    additional_info = models.TextField(max_length=1000, blank=True)
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    admin_notes = models.TextField(blank=True)
    outcome_notes = models.TextField(
        blank=True,
        help_text='Recorded distribution outcome after review/handover.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Item Request'
        verbose_name_plural = 'Item Requests'
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['requester', 'status']),
        ]

    def __str__(self):
        return f'{self.requested_item} — {self.get_status_display()}'

    @property
    def can_user_cancel(self):
        return self.status == self.Status.PENDING

    def set_status(self, new_status, changed_by=None, note=''):
        """Transition request status and record timestamped history."""
        prev = self.status
        self.status = new_status
        self.save()
        RequestStatusHistory.objects.create(
            item_request=self,
            previous_status=prev,
            new_status=new_status,
            note=note,
            changed_by=changed_by,
        )


class RequestStatusHistory(models.Model):
    """Timestamped log of status changes for an item request."""

    item_request = models.ForeignKey(
        ItemRequest,
        on_delete=models.CASCADE,
        related_name='status_history',
    )
    previous_status = models.CharField(max_length=32, blank=True)
    new_status = models.CharField(max_length=32, choices=ItemRequest.Status.choices)
    note = models.TextField(blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='request_status_changes',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Request Status History'
        verbose_name_plural = 'Request Status History'

    def __str__(self):
        return f'{self.item_request.requested_item}: {self.previous_status or "new"} → {self.new_status}'


class DonationMatch(models.Model):
    """Potential donor-receiver match suggested by smart matching for admin review.

    Never automatically reserves or allocates a donation.
    """

    class Status(models.TextChoices):
        SUGGESTED = 'suggested', 'Suggested Match'
        UNDER_REVIEW = 'under_review', 'Under Review'
        CONFIRMED = 'confirmed', 'Confirmed by Admin'
        DISMISSED = 'dismissed', 'Dismissed'

    item_request = models.ForeignKey(
        ItemRequest,
        on_delete=models.CASCADE,
        related_name='matches',
    )
    donation = models.ForeignKey(
        Donation,
        on_delete=models.CASCADE,
        related_name='potential_matches',
    )
    match_score = models.PositiveSmallIntegerField(default=0)
    match_reasons = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SUGGESTED,
        db_index=True,
    )
    admin_notes = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_matches',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-match_score', '-created_at']
        verbose_name = 'Donation Match'
        verbose_name_plural = 'Potential Donor-Request Matches'
        constraints = [
            models.UniqueConstraint(
                fields=['item_request', 'donation'],
                name='unique_request_donation_match',
            ),
        ]

    def __str__(self):
        return f'Request #{self.item_request_id} ↔ Donation #{self.donation_id} ({self.match_score}%)'
