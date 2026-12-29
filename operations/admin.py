from django.contrib import admin, messages
from django.utils import timezone

from donations.models import Donation
from notifications.models import Notification
from notifications.services import notify_user
from requests_app.models import ItemRequest
from .models import AuditLog, DistributionRecord, VolunteerProfile, VolunteerTask


def log_audit(actor, action, target_model, target_id, summary):
    AuditLog.objects.create(
        actor=actor,
        action=action,
        target_model=target_model,
        target_id=str(target_id),
        summary=summary[:1000],
    )


@admin.register(VolunteerProfile)
class VolunteerProfileAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'user', 'role', 'city', 'phone_number', 'status', 'created_at')
    list_filter = ('status', 'role', 'city', 'created_at')
    search_fields = ('full_name', 'user__email', 'phone_number', 'city')
    readonly_fields = ('approved_at', 'created_at', 'updated_at')
    actions = ('approve_volunteers', 'set_inactive', 'reject_volunteers')

    @admin.action(description='Approve selected volunteers')
    def approve_volunteers(self, request, queryset):
        now = timezone.now()
        updated = 0
        for vol in queryset:
            vol.status = VolunteerProfile.Status.ACTIVE
            if vol.approved_at is None:
                vol.approved_at = now
            vol.save(update_fields=['status', 'approved_at', 'updated_at'])
            notify_user(
                vol.user,
                'Volunteer Application Approved',
                f'Your volunteer application ({vol.get_role_display()}) has been approved by Youth For Change Foundation.',
                notification_type=Notification.Type.VOLUNTEER,
                link_url='/operations/volunteer/dashboard/',
            )
            log_audit(request.user, 'APPROVE_VOLUNTEER', 'VolunteerProfile', vol.pk, f'Approved volunteer {vol.full_name}.')
            updated += 1
        self.message_user(request, f'{updated} volunteer(s) approved.', messages.SUCCESS)

    @admin.action(description='Mark selected volunteers Inactive')
    def set_inactive(self, request, queryset):
        updated = queryset.update(status=VolunteerProfile.Status.INACTIVE, updated_at=timezone.now())
        self.message_user(request, f'{updated} volunteer(s) marked inactive.', messages.INFO)

    @admin.action(description='Reject selected volunteer applications')
    def reject_volunteers(self, request, queryset):
        updated = 0
        for vol in queryset:
            vol.status = VolunteerProfile.Status.REJECTED
            vol.save(update_fields=['status', 'updated_at'])
            notify_user(
                vol.user,
                'Volunteer Application Update',
                'Your volunteer application was not approved at this time. Please contact Youth For Change Foundation for details.',
                notification_type=Notification.Type.VOLUNTEER,
                link_url='/operations/volunteer/dashboard/',
            )
            log_audit(request.user, 'REJECT_VOLUNTEER', 'VolunteerProfile', vol.pk, f'Rejected volunteer {vol.full_name}.')
            updated += 1
        self.message_user(request, f'{updated} volunteer(s) rejected.', messages.WARNING)


class VolunteerTaskInline(admin.TabularInline):
    model = VolunteerTask
    extra = 0
    fields = ('volunteer', 'task_type', 'title', 'due_date', 'status')


@admin.register(DistributionRecord)
class DistributionRecordAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'donation',
        'item_request',
        'assigned_volunteer',
        'collection_date',
        'distribution_date',
        'status',
        'handover_confirmed_by_admin',
    )
    list_filter = ('status', 'handover_confirmed_by_admin', 'collection_date', 'distribution_date')
    search_fields = ('donation__title', 'item_request__requested_item', 'assigned_volunteer__full_name', 'admin_notes')
    readonly_fields = ('handover_confirmed_at', 'created_by', 'created_at', 'updated_at')
    inlines = (VolunteerTaskInline,)
    actions = ('mark_collected', 'mark_distribution_scheduled', 'confirm_handover_completed')

    def save_model(self, request, obj, form, change):
        if not change and obj.created_by is None:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        if obj.status == DistributionRecord.Status.SCHEDULED:
            obj.donation.set_status(Donation.Status.COLLECTION_SCHEDULED, changed_by=request.user, note='Collection scheduled.')
            notify_user(
                obj.donation.donor,
                'Collection Scheduled',
                f'Collection has been scheduled for your donation "{obj.donation.title}".',
                notification_type=Notification.Type.DISTRIBUTION,
                link_url=obj.donation.get_absolute_url(),
            )
        log_audit(request.user, 'SAVE_DISTRIBUTION', 'DistributionRecord', obj.pk, f'Saved distribution #{obj.pk} ({obj.get_status_display()}).')

    @admin.action(description='Mark selected as Collected')
    def mark_collected(self, request, queryset):
        updated = 0
        for rec in queryset:
            rec.status = DistributionRecord.Status.COLLECTED
            rec.save(update_fields=['status', 'updated_at'])
            rec.donation.set_status(Donation.Status.COLLECTED, changed_by=request.user, note='Item collected by foundation.')
            notify_user(
                rec.donation.donor,
                'Item Collected',
                f'Your donated item "{rec.donation.title}" has been collected by Youth For Change Foundation.',
                notification_type=Notification.Type.DISTRIBUTION,
                link_url=rec.donation.get_absolute_url(),
            )
            log_audit(request.user, 'COLLECT_ITEM', 'DistributionRecord', rec.pk, f'Marked distribution #{rec.pk} collected.')
            updated += 1
        self.message_user(request, f'{updated} record(s) marked as collected.', messages.SUCCESS)

    @admin.action(description='Mark selected as Distribution Scheduled')
    def mark_distribution_scheduled(self, request, queryset):
        updated = 0
        for rec in queryset:
            rec.status = DistributionRecord.Status.OUT_FOR_DISTRIBUTION
            rec.save(update_fields=['status', 'updated_at'])
            rec.donation.set_status(Donation.Status.READY_FOR_DISTRIBUTION, changed_by=request.user, note='Ready / scheduled for distribution.')
            if rec.item_request:
                rec.item_request.set_status(ItemRequest.Status.SCHEDULED, changed_by=request.user, note='Distribution scheduled.')
                notify_user(
                    rec.item_request.requester,
                    'Distribution Scheduled',
                    f'Distribution has been scheduled for your request "{rec.item_request.requested_item}".',
                    notification_type=Notification.Type.DISTRIBUTION,
                    link_url='/accounts/dashboard/',
                )
            updated += 1
        self.message_user(request, f'{updated} record(s) scheduled for distribution.', messages.INFO)

    @admin.action(description='Confirm handover & mark Completed')
    def confirm_handover_completed(self, request, queryset):
        now = timezone.now()
        updated = 0
        for rec in queryset:
            rec.status = DistributionRecord.Status.COMPLETED
            rec.handover_confirmed_by_admin = True
            rec.handover_confirmed_at = now
            rec.save(update_fields=['status', 'handover_confirmed_by_admin', 'handover_confirmed_at', 'updated_at'])
            rec.donation.set_status(Donation.Status.COMPLETED, changed_by=request.user, note='Handover confirmed and completed.')
            notify_user(
                rec.donation.donor,
                'Distribution Completed',
                f'Your donation "{rec.donation.title}" has been distributed and completed. Thank you for your kindness!',
                notification_type=Notification.Type.DISTRIBUTION,
                link_url=rec.donation.get_absolute_url(),
            )
            if rec.item_request:
                rec.item_request.set_status(ItemRequest.Status.COMPLETED, changed_by=request.user, note='Item received and handover confirmed.')
                notify_user(
                    rec.item_request.requester,
                    'Request Completed',
                    f'Your request for "{rec.item_request.requested_item}" has been completed.',
                    notification_type=Notification.Type.REQUEST,
                    link_url='/accounts/dashboard/',
                )
            log_audit(request.user, 'CONFIRM_HANDOVER', 'DistributionRecord', rec.pk, f'Confirmed handover for distribution #{rec.pk}.')
            updated += 1
        self.message_user(request, f'{updated} handover(s) confirmed and completed.', messages.SUCCESS)


@admin.register(VolunteerTask)
class VolunteerTaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'volunteer', 'task_type', 'distribution', 'due_date', 'status', 'created_at')
    list_filter = ('status', 'task_type', 'due_date')
    search_fields = ('title', 'instructions', 'volunteer__full_name')
    readonly_fields = ('completed_at', 'created_at', 'updated_at')

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            notify_user(
                obj.volunteer.user,
                'New Volunteer Task Assigned',
                f'You have been assigned a new {obj.get_task_type_display().lower()} task: "{obj.title}".',
                notification_type=Notification.Type.VOLUNTEER,
                link_url='/operations/volunteer/dashboard/',
            )
            log_audit(request.user, 'ASSIGN_TASK', 'VolunteerTask', obj.pk, f'Assigned task "{obj.title}" to {obj.volunteer.full_name}.')


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'actor', 'action', 'target_model', 'target_id', 'summary')
    list_filter = ('action', 'target_model', 'created_at')
    search_fields = ('summary', 'action', 'target_model', 'actor__username')
    readonly_fields = ('actor', 'action', 'target_model', 'target_id', 'summary', 'created_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
