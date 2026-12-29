from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from ai_services.matching import find_matching_donations_for_request
from donations.models import Category, Donation
from notifications.models import Notification
from notifications.services import notify_user
from operations.models import VolunteerProfile
from requests_app.models import ItemRequest
from .forms import LoginForm, ProfileUpdateForm, RegistrationForm
from .models import UserProfile, VerificationLog

User = get_user_model()


def _get_or_create_profile(user):
    profile, _ = UserProfile.objects.get_or_create(
        user=user,
        defaults={
            'full_name': user.get_full_name() or user.username,
            'phone_number': '',
            'city': 'Solapur',
        },
    )
    return profile


def register_view(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            full_name = form.cleaned_data['full_name']
            with transaction.atomic():
                user = User.objects.create_user(
                    username=email,
                    email=email,
                    password=form.cleaned_data['password'],
                    first_name=full_name[:150],
                )
                UserProfile.objects.create(
                    user=user,
                    full_name=full_name,
                    phone_number=form.cleaned_data['phone_number'],
                    city=form.cleaned_data['city'],
                    address=form.cleaned_data['address'],
                )
            login(request, user, backend='accounts.backends.EmailOrUsernameBackend')
            messages.success(
                request,
                f'Welcome to YFC ShareCare, {full_name}! Your account has been created.',
            )
            return redirect('accounts:dashboard')
    else:
        form = RegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')

    next_url = request.GET.get('next') or request.POST.get('next') or ''

    if request.method == 'POST':
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            profile = getattr(user, 'profile', None)
            display_name = profile.full_name if profile else (user.first_name or user.username)
            messages.success(request, f'Welcome back, {display_name}!')
            if next_url and url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect('accounts:dashboard')
    else:
        form = LoginForm(request=request)

    return render(request, 'accounts/login.html', {'form': form, 'next': next_url})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out safely. Thank you for being part of YFC ShareCare.')
    return redirect('core:home')


@login_required
def dashboard_view(request):
    profile = _get_or_create_profile(request.user)
    user_donations = (
        Donation.objects.filter(donor=request.user)
        .select_related('category')
        .order_by('-created_at')
    )
    user_requests = (
        ItemRequest.objects.filter(requester=request.user)
        .select_related('category', 'donation')
        .order_by('-created_at')
    )

    donation_filter = request.GET.get('donation_status', 'all')
    allowed_donation_filters = {'all', 'pending', 'approved', 'completed', 'rejected', 'withdrawn'}
    if donation_filter not in allowed_donation_filters:
        donation_filter = 'all'

    filtered_donations = user_donations
    if donation_filter != 'all':
        filtered_donations = user_donations.filter(status=donation_filter)

    # AI-Suggested Matching Donations for the user's own active requests (no private donor info)
    active_requests = user_requests.filter(status__in=ItemRequest.ACTIVE_STATUSES)[:5]
    suggested_matches = []
    seen_donation_ids = set()
    for req in active_requests:
        if req.donation_id:
            continue
        for match in find_matching_donations_for_request(req, min_score=35, limit=3):
            don = match['donation']
            if don.pk not in seen_donation_ids:
                seen_donation_ids.add(don.pk)
                suggested_matches.append({
                    'request': req,
                    'donation': don,
                    'score': match['score'],
                    'reasons': match['reasons'],
                })
    suggested_matches.sort(key=lambda item: -item['score'])
    suggested_matches = suggested_matches[:6]

    # Recent donation activity (most recently updated own donations)
    recent_activity = user_donations.order_by('-updated_at')[:5]

    # Progress step mapping for each request
    progress_map = {
        ItemRequest.Status.PENDING: 1,
        ItemRequest.Status.UNDER_REVIEW: 2,
        ItemRequest.Status.APPROVED: 3,
        ItemRequest.Status.FULFILLED: 4,
    }
    requests_with_progress = [
        {'req': req, 'step': progress_map.get(req.status, 0)}
        for req in user_requests
    ]

    # Recommended categories (active categories with approved items first)
    recommended_categories = (
        Category.objects.filter(is_active=True)
        .annotate(
            approved_count=Count(
                'donations',
                filter=Q(donations__status=Donation.Status.APPROVED),
            )
        )
        .order_by('-approved_count', 'display_order')[:4]
    )

    context = {
        'profile': profile,
        'donations': filtered_donations,
        'all_donations_count': user_donations.count(),
        'pending_count': user_donations.filter(status=Donation.Status.PENDING).count(),
        'approved_count': user_donations.filter(status__in=Donation.PUBLIC_AVAILABLE_STATUSES).count(),
        'completed_count': user_donations.filter(status__in=Donation.DISTRIBUTED_STATUSES).count(),
        'rejected_count': user_donations.filter(status=Donation.Status.REJECTED).count(),
        'item_requests': user_requests,
        'requests_with_progress': requests_with_progress,
        'requests_count': user_requests.count(),
        'active_requests_count': user_requests.filter(status__in=ItemRequest.ACTIVE_STATUSES).count(),
        'donation_filter': donation_filter,
        'suggested_matches': suggested_matches,
        'recent_activity': recent_activity,
        'recommended_categories': recommended_categories,
        'recent_notifications': Notification.objects.filter(recipient=request.user).order_by('-created_at')[:5],
        'unread_notifications_count': Notification.objects.filter(recipient=request.user, is_read=False).count(),
        'volunteer_profile': VolunteerProfile.objects.filter(user=request.user).first(),
    }
    return render(request, 'accounts/dashboard.html', context)


@login_required
def verification_request_view(request):
    """Allow a user to request foundation verification for their account."""
    profile = _get_or_create_profile(request.user)
    logs = profile.verification_logs.order_by('-created_at')[:15]

    if request.method == 'POST':
        if profile.verification_status in (UserProfile.VerificationStatus.PENDING, UserProfile.VerificationStatus.VERIFIED):
            messages.info(request, f'Your account is already {profile.get_verification_status_display()}.')
            return redirect('accounts:verification')
        prev = profile.verification_status
        profile.verification_status = UserProfile.VerificationStatus.PENDING
        profile.verification_submitted_at = timezone.now()
        profile.save(update_fields=['verification_status', 'verification_submitted_at', 'updated_at'])
        VerificationLog.objects.create(
            profile=profile,
            previous_status=prev,
            new_status=UserProfile.VerificationStatus.PENDING,
            notes='User requested account verification.',
            reviewed_by=request.user,
        )
        notify_user(
            request.user,
            'Verification Request Submitted',
            'Your foundation verification request is pending review by Youth For Change Foundation.',
            notification_type=Notification.Type.VERIFICATION,
            link_url='/accounts/verification/',
        )
        messages.success(request, 'Verification request submitted. Our foundation team will review it soon.')
        return redirect('accounts:verification')

    return render(
        request,
        'accounts/verification.html',
        {'profile': profile, 'verification_logs': logs},
    )


@login_required
def edit_profile_view(request):
    profile = _get_or_create_profile(request.user)

    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, instance=profile)
        if form.is_valid():
            updated_profile = form.save()
            request.user.first_name = updated_profile.full_name[:150]
            request.user.save(update_fields=['first_name'])
            messages.success(request, 'Your profile details have been updated.')
            return redirect('accounts:dashboard')
    else:
        form = ProfileUpdateForm(instance=profile)

    return render(request, 'accounts/edit_profile.html', {'form': form, 'profile': profile})
