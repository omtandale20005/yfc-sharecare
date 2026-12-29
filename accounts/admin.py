from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils import timezone

from notifications.models import Notification
from notifications.services import notify_user
from operations.admin import log_audit
from .models import UserProfile, VerificationLog

User = get_user_model()


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    verbose_name_plural = 'Profile Information'
    fields = ('full_name', 'phone_number', 'city', 'address', 'created_at', 'updated_at')
    readonly_fields = ('created_at', 'updated_at')


class CustomUserAdmin(BaseUserAdmin):
    inlines = (UserProfileInline,)
    list_display = ('username', 'email', 'get_full_name_profile', 'get_city', 'is_staff', 'is_active', 'date_joined')
    list_filter = ('is_staff', 'is_active', 'profile__city')
    search_fields = ('username', 'email', 'profile__full_name', 'profile__phone_number', 'profile__city')

    @admin.display(description='Full Name')
    def get_full_name_profile(self, obj):
        profile = getattr(obj, 'profile', None)
        return profile.full_name if profile else obj.get_full_name() or '—'

    @admin.display(description='City')
    def get_city(self, obj):
        profile = getattr(obj, 'profile', None)
        return profile.city if profile else '—'


admin.site.unregister(User)
admin.site.register(User, CustomUserAdmin)


class VerificationLogInline(admin.TabularInline):
    model = VerificationLog
    extra = 0
    readonly_fields = ('previous_status', 'new_status', 'notes', 'reviewed_by', 'created_at')
    can_delete = False


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'user', 'phone_number', 'city', 'verification_status', 'verified_at', 'created_at')
    search_fields = ('full_name', 'user__email', 'phone_number', 'city')
    list_filter = ('verification_status', 'city', 'created_at')
    readonly_fields = ('verification_submitted_at', 'verified_at', 'created_at', 'updated_at')
    inlines = (VerificationLogInline,)
    actions = ('approve_verification', 'reject_verification')

    @admin.action(description='Approve verification for selected users')
    def approve_verification(self, request, queryset):
        now = timezone.now()
        updated = 0
        for profile in queryset:
            prev = profile.verification_status
            profile.verification_status = UserProfile.VerificationStatus.VERIFIED
            profile.verified_at = now
            profile.save(update_fields=['verification_status', 'verified_at', 'updated_at'])
            VerificationLog.objects.create(
                profile=profile,
                previous_status=prev,
                new_status=UserProfile.VerificationStatus.VERIFIED,
                notes='Approved by foundation administrator.',
                reviewed_by=request.user,
            )
            notify_user(
                profile.user,
                'Account Verification Approved',
                'Your YFC ShareCare account has been verified by Youth For Change Foundation.',
                notification_type=Notification.Type.VERIFICATION,
                link_url='/accounts/verification/',
            )
            log_audit(request.user, 'VERIFY_USER', 'UserProfile', profile.pk, f'Verified user {profile.full_name}.')
            updated += 1
        self.message_user(request, f'{updated} user account(s) verified.', messages.SUCCESS)

    @admin.action(description='Reject verification for selected users')
    def reject_verification(self, request, queryset):
        updated = 0
        for profile in queryset:
            prev = profile.verification_status
            profile.verification_status = UserProfile.VerificationStatus.REJECTED
            profile.save(update_fields=['verification_status', 'updated_at'])
            VerificationLog.objects.create(
                profile=profile,
                previous_status=prev,
                new_status=UserProfile.VerificationStatus.REJECTED,
                notes='Rejected by foundation administrator.',
                reviewed_by=request.user,
            )
            notify_user(
                profile.user,
                'Verification Request Update',
                'Your verification request could not be approved at this time. Please contact Youth For Change Foundation if you need help.',
                notification_type=Notification.Type.VERIFICATION,
                link_url='/accounts/verification/',
            )
            log_audit(request.user, 'REJECT_VERIFICATION', 'UserProfile', profile.pk, f'Rejected verification for {profile.full_name}.')
            updated += 1
        self.message_user(request, f'{updated} verification request(s) rejected.', messages.WARNING)


@admin.register(VerificationLog)
class VerificationLogAdmin(admin.ModelAdmin):
    list_display = ('profile', 'previous_status', 'new_status', 'reviewed_by', 'created_at')
    list_filter = ('new_status', 'created_at')
    readonly_fields = ('profile', 'previous_status', 'new_status', 'notes', 'reviewed_by', 'created_at')
