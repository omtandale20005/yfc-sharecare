from django.contrib import admin, messages
from django.utils import timezone

from notifications.models import Notification
from notifications.services import notify_user
from operations.admin import log_audit
from .models import DonationMatch, ItemRequest, RequestStatusHistory


class RequestStatusHistoryInline(admin.TabularInline):
    model = RequestStatusHistory
    extra = 0
    readonly_fields = ('previous_status', 'new_status', 'note', 'changed_by', 'created_at')
    can_delete = False


@admin.register(ItemRequest)
class ItemRequestAdmin(admin.ModelAdmin):
    list_display = (
        'requested_item',
        'requester_display',
        'category',
        'quantity_required',
        'city',
        'donation',
        'status',
        'created_at',
    )
    list_filter = ('status', 'category', 'city', 'created_at')
    search_fields = (
        'requested_item',
        'reason',
        'city',
        'requester__email',
        'requester__profile__full_name',
    )
    readonly_fields = ('created_at', 'updated_at')
    list_per_page = 25
    inlines = (RequestStatusHistoryInline,)
    actions = (
        'mark_under_review',
        'approve_requests',
        'mark_matching_found',
        'mark_scheduled',
        'mark_completed',
        'mark_fulfilled',
        'reject_requests',
    )
    fieldsets = (
        ('Request Details', {
            'fields': ('requester', 'donation', 'requested_item', 'category', 'reason', 'quantity_required', 'city', 'additional_info'),
        }),
        ('Review, Status & Outcome', {
            'fields': ('status', 'admin_notes', 'outcome_notes', 'created_at', 'updated_at'),
        }),
    )

    def save_model(self, request, obj, form, change):
        prev_status = ''
        if change and obj.pk:
            old = ItemRequest.objects.filter(pk=obj.pk).first()
            if old:
                prev_status = old.status
        super().save_model(request, obj, form, change)
        if change and prev_status != obj.status:
            RequestStatusHistory.objects.create(
                item_request=obj,
                previous_status=prev_status,
                new_status=obj.status,
                note=obj.admin_notes or 'Status updated by administrator.',
                changed_by=request.user,
            )
            notify_user(
                obj.requester,
                f'Request Update: {obj.get_status_display()}',
                f'Your request for "{obj.requested_item}" is now {obj.get_status_display()}.',
                notification_type=Notification.Type.REQUEST,
                link_url='/accounts/dashboard/',
            )
            log_audit(request.user, 'REQUEST_STATUS', 'ItemRequest', obj.pk, f'"{obj.requested_item}": {prev_status} → {obj.status}')

    @admin.display(description='Requester')
    def requester_display(self, obj):
        profile = getattr(obj.requester, 'profile', None)
        return profile.full_name if profile else obj.requester.username

    def _bulk_req_transition(self, request, queryset, new_status, note, title):
        updated = 0
        for req in queryset.exclude(status=ItemRequest.Status.CANCELLED):
            req.set_status(new_status, changed_by=request.user, note=note)
            notify_user(
                req.requester,
                title,
                f'Your request for "{req.requested_item}" is now {req.get_status_display()}.',
                notification_type=Notification.Type.REQUEST,
                link_url='/accounts/dashboard/',
            )
            log_audit(request.user, 'BULK_REQUEST_STATUS', 'ItemRequest', req.pk, f'"{req.requested_item}" → {new_status}')
            updated += 1
        return updated

    @admin.action(description='Mark selected requests as Under Review')
    def mark_under_review(self, request, queryset):
        n = self._bulk_req_transition(request, queryset, ItemRequest.Status.UNDER_REVIEW, 'Moved to review.', 'Request Reviewed')
        self.message_user(request, f'{n} request(s) marked as under review.', messages.INFO)

    @admin.action(description='Approve selected requests')
    def approve_requests(self, request, queryset):
        n = self._bulk_req_transition(request, queryset, ItemRequest.Status.APPROVED, 'Approved by foundation.', 'Request Approved')
        self.message_user(request, f'{n} request(s) approved.', messages.SUCCESS)

    @admin.action(description='Mark selected as Matching Found')
    def mark_matching_found(self, request, queryset):
        n = self._bulk_req_transition(request, queryset, ItemRequest.Status.MATCHING_FOUND, 'Potential match identified.', 'Potential Match Found')
        self.message_user(request, f'{n} request(s) marked Matching Found.', messages.INFO)

    @admin.action(description='Mark selected as Collection/Distribution Scheduled')
    def mark_scheduled(self, request, queryset):
        n = self._bulk_req_transition(request, queryset, ItemRequest.Status.SCHEDULED, 'Distribution scheduled.', 'Distribution Scheduled')
        self.message_user(request, f'{n} request(s) marked scheduled.', messages.INFO)

    @admin.action(description='Mark selected requests as Completed')
    def mark_completed(self, request, queryset):
        n = self._bulk_req_transition(request, queryset, ItemRequest.Status.COMPLETED, 'Request completed.', 'Request Completed')
        self.message_user(request, f'{n} request(s) marked Completed.', messages.SUCCESS)

    @admin.action(description='Mark selected requests as Fulfilled')
    def mark_fulfilled(self, request, queryset):
        n = self._bulk_req_transition(request, queryset, ItemRequest.Status.FULFILLED, 'Request fulfilled.', 'Request Completed')
        self.message_user(request, f'{n} request(s) marked as fulfilled.', messages.SUCCESS)

    @admin.action(description='Reject selected requests')
    def reject_requests(self, request, queryset):
        n = self._bulk_req_transition(request, queryset, ItemRequest.Status.REJECTED, 'Rejected by admin.', 'Request Update')
        self.message_user(request, f'{n} request(s) marked as rejected.', messages.WARNING)


@admin.register(DonationMatch)
class DonationMatchAdmin(admin.ModelAdmin):
    list_display = (
        'item_request',
        'donation',
        'match_score',
        'status',
        'match_reasons',
        'reviewed_by',
        'created_at',
    )
    list_filter = ('status', 'donation__category', 'created_at')
    search_fields = (
        'item_request__requested_item',
        'donation__title',
        'match_reasons',
        'donation__city',
    )
    readonly_fields = ('match_score', 'match_reasons', 'reviewed_by', 'reviewed_at', 'created_at', 'updated_at')
    actions = ('confirm_matches', 'mark_under_review', 'dismiss_matches')

    @admin.action(description='Confirm selected potential matches')
    def confirm_matches(self, request, queryset):
        now = timezone.now()
        updated = 0
        for match in queryset:
            match.status = DonationMatch.Status.CONFIRMED
            match.reviewed_by = request.user
            match.reviewed_at = now
            match.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'updated_at'])
            notify_user(
                match.item_request.requester,
                'Potential Match Confirmed',
                f'Our foundation team confirmed a match for your request "{match.item_request.requested_item}".',
                notification_type=Notification.Type.MATCH,
                link_url='/accounts/dashboard/',
            )
            log_audit(request.user, 'CONFIRM_MATCH', 'DonationMatch', match.pk, f'Confirmed match #{match.pk}.')
            updated += 1
        self.message_user(request, f'{updated} match(es) confirmed by admin.', messages.SUCCESS)

    @admin.action(description='Mark selected matches as Under Review')
    def mark_under_review(self, request, queryset):
        updated = queryset.update(
            status=DonationMatch.Status.UNDER_REVIEW,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
            updated_at=timezone.now(),
        )
        self.message_user(request, f'{updated} match(es) marked under review.', messages.INFO)

    @admin.action(description='Dismiss selected matches')
    def dismiss_matches(self, request, queryset):
        updated = queryset.update(
            status=DonationMatch.Status.DISMISSED,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
            updated_at=timezone.now(),
        )
        self.message_user(request, f'{updated} match(es) dismissed.', messages.WARNING)


@admin.register(RequestStatusHistory)
class RequestStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('item_request', 'previous_status', 'new_status', 'changed_by', 'created_at')
    list_filter = ('new_status', 'created_at')
    readonly_fields = ('item_request', 'previous_status', 'new_status', 'note', 'changed_by', 'created_at')
