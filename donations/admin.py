from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from notifications.models import Notification
from notifications.services import notify_user
from operations.admin import log_audit
from .models import Category, Donation, DonationStatusHistory


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'display_order', 'is_active', 'donation_count')
    list_editable = ('display_order', 'is_active')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name', 'description')
    list_filter = ('is_active',)

    @admin.display(description='Donations')
    def donation_count(self, obj):
        return obj.donations.count()


class DonationStatusHistoryInline(admin.TabularInline):
    model = DonationStatusHistory
    extra = 0
    readonly_fields = ('previous_status', 'new_status', 'note', 'changed_by', 'created_at')
    can_delete = False


@admin.register(Donation)
class DonationAdmin(admin.ModelAdmin):
    list_display = (
        'thumbnail',
        'title',
        'donor_display',
        'category',
        'condition',
        'quantity',
        'city',
        'status',
        'created_at',
    )
    list_filter = ('status', 'category', 'condition', 'ai_assisted', 'city', 'created_at')
    search_fields = ('title', 'description', 'keywords', 'city', 'donor__email', 'donor__profile__full_name')
    readonly_fields = ('image_preview', 'approved_at', 'completed_at', 'created_at', 'updated_at')
    list_per_page = 25
    inlines = (DonationStatusHistoryInline,)
    actions = (
        'approve_donations',
        'mark_available',
        'mark_collected',
        'mark_ready_for_distribution',
        'mark_distributed',
        'mark_completed',
        'reject_donations',
        'cancel_donations',
    )
    fieldsets = (
        ('Item Details', {
            'fields': (
                'donor',
                'title',
                'category',
                'description',
                'condition',
                'quantity',
                'city',
                'keywords',
                'additional_info',
                'ai_assisted',
            ),
        }),
        ('Photo', {
            'fields': ('image', 'image_preview'),
        }),
        ('Review & Status', {
            'fields': ('status', 'admin_notes', 'approved_at', 'completed_at', 'created_at', 'updated_at'),
        }),
    )

    def save_model(self, request, obj, form, change):
        prev_status = ''
        if change and obj.pk:
            old = Donation.objects.filter(pk=obj.pk).first()
            if old:
                prev_status = old.status
        super().save_model(request, obj, form, change)
        if change and prev_status != obj.status:
            DonationStatusHistory.objects.create(
                donation=obj,
                previous_status=prev_status,
                new_status=obj.status,
                note=obj.admin_notes or 'Status updated by administrator.',
                changed_by=request.user,
            )
            log_audit(request.user, 'DONATION_STATUS', 'Donation', obj.pk, f'"{obj.title}": {prev_status} → {obj.status}')
            notify_user(
                obj.donor,
                f'Donation Status: {obj.get_status_display()}',
                f'Your donation "{obj.title}" is now {obj.get_status_display()}.',
                notification_type=Notification.Type.DONATION,
                link_url=obj.get_absolute_url(),
            )

    @admin.display(description='Photo')
    def thumbnail(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="width:48px;height:48px;object-fit:cover;border-radius:6px;" alt="" />',
                obj.image.url,
            )
        return '—'

    @admin.display(description='Preview')
    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="max-width:280px;max-height:220px;object-fit:cover;border-radius:10px;" alt="" />',
                obj.image.url,
            )
        return 'No image uploaded.'

    @admin.display(description='Donor')
    def donor_display(self, obj):
        profile = getattr(obj.donor, 'profile', None)
        return profile.full_name if profile else obj.donor.username

    def _bulk_transition(self, request, queryset, new_status, note, notif_title, refresh_matches=False):
        updated = 0
        for donation in queryset.exclude(status=Donation.Status.WITHDRAWN):
            donation.set_status(new_status, changed_by=request.user, note=note)
            notify_user(
                donation.donor,
                notif_title,
                f'Your donation "{donation.title}" is now {donation.get_status_display()}.',
                notification_type=Notification.Type.DONATION,
                link_url=donation.get_absolute_url(),
            )
            log_audit(request.user, 'BULK_DONATION_STATUS', 'Donation', donation.pk, f'"{donation.title}" → {new_status}')
            updated += 1
        if updated and refresh_matches:
            from ai_services.matching import refresh_all_potential_matches
            refresh_all_potential_matches()
        return updated

    @admin.action(description='Approve selected donations')
    def approve_donations(self, request, queryset):
        n = self._bulk_transition(request, queryset, Donation.Status.APPROVED, 'Approved by admin.', 'Donation Approved', refresh_matches=True)
        self.message_user(request, f'{n} donation(s) approved and published.', messages.SUCCESS)

    @admin.action(description='Mark selected donations as Available')
    def mark_available(self, request, queryset):
        n = self._bulk_transition(request, queryset, Donation.Status.AVAILABLE, 'Marked available for community.', 'Donation Available', refresh_matches=True)
        self.message_user(request, f'{n} donation(s) marked as Available.', messages.SUCCESS)

    @admin.action(description='Mark selected donations as Collected')
    def mark_collected(self, request, queryset):
        n = self._bulk_transition(request, queryset, Donation.Status.COLLECTED, 'Item collected.', 'Item Collected')
        self.message_user(request, f'{n} donation(s) marked as Collected.', messages.INFO)

    @admin.action(description='Mark selected as Ready for Distribution')
    def mark_ready_for_distribution(self, request, queryset):
        n = self._bulk_transition(request, queryset, Donation.Status.READY_FOR_DISTRIBUTION, 'Ready for distribution.', 'Ready for Distribution')
        self.message_user(request, f'{n} donation(s) marked Ready for Distribution.', messages.INFO)

    @admin.action(description='Mark selected as Distributed')
    def mark_distributed(self, request, queryset):
        n = self._bulk_transition(request, queryset, Donation.Status.DISTRIBUTED, 'Item distributed.', 'Item Distributed')
        self.message_user(request, f'{n} donation(s) marked as Distributed.', messages.SUCCESS)

    @admin.action(description='Mark selected donations as Completed')
    def mark_completed(self, request, queryset):
        n = self._bulk_transition(request, queryset, Donation.Status.COMPLETED, 'Distribution completed.', 'Distribution Completed')
        self.message_user(request, f'{n} donation(s) marked as Completed.', messages.SUCCESS)

    @admin.action(description='Reject selected donations')
    def reject_donations(self, request, queryset):
        n = self._bulk_transition(request, queryset, Donation.Status.REJECTED, 'Rejected by admin.', 'Donation Rejected')
        self.message_user(request, f'{n} donation(s) marked as Rejected.', messages.WARNING)

    @admin.action(description='Cancel selected donations')
    def cancel_donations(self, request, queryset):
        n = self._bulk_transition(request, queryset, Donation.Status.CANCELLED, 'Cancelled by admin.', 'Donation Cancelled')
        self.message_user(request, f'{n} donation(s) cancelled.', messages.WARNING)


@admin.register(DonationStatusHistory)
class DonationStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('donation', 'previous_status', 'new_status', 'changed_by', 'created_at')
    list_filter = ('new_status', 'created_at')
    readonly_fields = ('donation', 'previous_status', 'new_status', 'note', 'changed_by', 'created_at')
