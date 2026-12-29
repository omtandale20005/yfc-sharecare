import json

from django.contrib import admin, messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.models import UserProfile
from core.models import ContactMessage
from donations.models import Donation
from donations.validators import validate_donation_image
from notifications.models import Notification
from operations.models import AuditLog, DistributionRecord, VolunteerProfile
from requests_app.models import DonationMatch, ItemRequest
from .assistant import answer_assistant_question
from .matching import refresh_all_potential_matches
from .rate_limit import rate_limit_ai
from .services import SUPPORTED_LANGUAGES, analyze_donation_image, assist_item_request, get_active_ai_provider


@login_required
@require_POST
@rate_limit_ai(bucket='image_analysis')
def analyze_image_api(request):
    """Analyze an uploaded donation photo and return editable suggestions (EN / MR / HI)."""
    uploaded_file = request.FILES.get('image')
    if not uploaded_file:
        return JsonResponse(
            {'ok': False, 'error': 'Please choose an item image first before clicking Generate Description with AI.'},
            status=400,
        )

    try:
        validate_donation_image(uploaded_file)
    except ValidationError as exc:
        return JsonResponse(
            {'ok': False, 'error': ' '.join(exc.messages)},
            status=400,
        )

    language = (request.POST.get('language') or 'en').strip().lower()
    if language not in SUPPORTED_LANGUAGES:
        language = 'en'

    # Only pass non-personal optional item hint
    hint_text = (request.POST.get('hint') or '').strip()[:200]
    result = analyze_donation_image(uploaded_file, hint_text=hint_text, language=language)
    return JsonResponse(result)


@login_required
@require_POST
@rate_limit_ai(bucket='request_assistant')
def request_assistant_api(request):
    """Turn natural-language need text into an editable request draft."""
    try:
        if request.content_type and 'application/json' in request.content_type:
            payload = json.loads(request.body.decode('utf-8'))
            natural_text = payload.get('text', '')
        else:
            natural_text = request.POST.get('text', '')
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'error': 'Invalid request payload.'}, status=400)

    result = assist_item_request(natural_text)
    status_code = 200 if result.get('ok') else 400
    return JsonResponse(result, status=status_code)


@require_POST
@rate_limit_ai(bucket='chat_assistant', max_requests=25, window_seconds=60)
def sharecare_chat_api(request):
    """ShareCare Assistant chat endpoint grounded strictly in foundation facts."""
    try:
        if request.content_type and 'application/json' in request.content_type:
            payload = json.loads(request.body.decode('utf-8'))
            question = payload.get('message', '')
        else:
            question = request.POST.get('message', '')
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'error': 'Invalid message format.'}, status=400)

    result = answer_assistant_question(question)
    status_code = 200 if result.get('ok') else 400
    return JsonResponse(result, status=status_code)


def foundation_admin_dashboard_view(request):
    """Live Foundation Admin Dashboard powered 100% by real database records."""
    total_donations = Donation.objects.count()
    pending_donations = Donation.objects.filter(status=Donation.Status.PENDING).count()
    approved_donations = Donation.objects.filter(status=Donation.Status.APPROVED).count()
    rejected_donations = Donation.objects.filter(status=Donation.Status.REJECTED).count()
    completed_distributions = Donation.objects.filter(status=Donation.Status.COMPLETED).count()

    total_requests = ItemRequest.objects.count()
    pending_requests = ItemRequest.objects.filter(status=ItemRequest.Status.PENDING).count()
    fulfilled_requests = ItemRequest.objects.filter(status=ItemRequest.Status.FULFILLED).count()

    total_matches = DonationMatch.objects.exclude(status=DonationMatch.Status.DISMISSED).count()
    suggested_matches = DonationMatch.objects.filter(status=DonationMatch.Status.SUGGESTED).count()
    confirmed_matches = DonationMatch.objects.filter(status=DonationMatch.Status.CONFIRMED).count()

    # Phase 3 Operations metrics
    pending_verifications = UserProfile.objects.filter(verification_status=UserProfile.VerificationStatus.PENDING).count()
    verified_users = UserProfile.objects.filter(verification_status=UserProfile.VerificationStatus.VERIFIED).count()
    active_volunteers = VolunteerProfile.objects.filter(status=VolunteerProfile.Status.ACTIVE).count()
    pending_volunteers = VolunteerProfile.objects.filter(status=VolunteerProfile.Status.PENDING).count()
    scheduled_distributions = DistributionRecord.objects.filter(
        status__in=[DistributionRecord.Status.SCHEDULED, DistributionRecord.Status.OUT_FOR_DISTRIBUTION]
    ).count()
    unresolved_messages = ContactMessage.objects.filter(is_resolved=False).count()
    total_notifications = Notification.objects.count()
    recent_audit_logs = AuditLog.objects.select_related('actor').order_by('-created_at')[:10]
    recent_distributions = DistributionRecord.objects.select_related('donation', 'item_request', 'assigned_volunteer').order_by('-created_at')[:8]

    recent_pending_donations = (
        Donation.objects.filter(status=Donation.Status.PENDING)
        .select_related('category', 'donor', 'donor__profile')
        .order_by('-created_at')[:8]
    )
    recent_pending_requests = (
        ItemRequest.objects.filter(status=ItemRequest.Status.PENDING)
        .select_related('category', 'requester', 'requester__profile')
        .order_by('-created_at')[:8]
    )
    recent_matches = (
        DonationMatch.objects.exclude(status=DonationMatch.Status.DISMISSED)
        .select_related('item_request', 'donation', 'donation__category')
        .order_by('-match_score', '-created_at')[:10]
    )

    context = {
        **admin.site.each_context(request),
        'title': 'Foundation Control Panel',
        'ai_provider': get_active_ai_provider(),
        'stats': {
            'total_donations': total_donations,
            'pending_donations': pending_donations,
            'approved_donations': approved_donations,
            'rejected_donations': rejected_donations,
            'completed_distributions': completed_distributions,
            'total_requests': total_requests,
            'pending_requests': pending_requests,
            'fulfilled_requests': fulfilled_requests,
            'total_matches': total_matches,
            'suggested_matches': suggested_matches,
            'confirmed_matches': confirmed_matches,
            'pending_verifications': pending_verifications,
            'verified_users': verified_users,
            'active_volunteers': active_volunteers,
            'pending_volunteers': pending_volunteers,
            'scheduled_distributions': scheduled_distributions,
            'unresolved_messages': unresolved_messages,
            'total_notifications': total_notifications,
        },
        'recent_pending_donations': recent_pending_donations,
        'recent_pending_requests': recent_pending_requests,
        'recent_matches': recent_matches,
        'recent_distributions': recent_distributions,
        'recent_audit_logs': recent_audit_logs,
    }
    return render(request, 'admin/foundation_dashboard.html', context)


@require_POST
def refresh_matches_view(request):
    """Recalculate suggested donor-request matches from approved donations & active requests."""
    count = refresh_all_potential_matches()
    messages.success(request, f'Refreshed donor-request matching queue ({count} active match link(s) evaluated).')
    return redirect('foundation_admin_dashboard')
