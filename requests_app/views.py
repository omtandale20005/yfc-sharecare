from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from ai_services.matching import find_matching_donations_for_request, sync_matches_for_request
from donations.models import Donation
from notifications.models import Notification
from notifications.services import notify_user
from .forms import ItemRequestForm
from .models import ItemRequest, RequestStatusHistory


@login_required
def request_create_view(request, donation_id=None):
    target_donation_id = donation_id or request.GET.get('donation')
    linked_donation = None

    if target_donation_id:
        linked_donation = get_object_or_404(
            Donation.objects.select_related('category'),
            pk=target_donation_id,
            status__in=Donation.PUBLIC_AVAILABLE_STATUSES,
        )
        if linked_donation.donor_id == request.user.id:
            messages.error(request, 'You cannot request an item that you donated yourself.')
            return redirect('donations:detail', pk=linked_donation.pk)

        if ItemRequest.objects.filter(
            requester=request.user,
            donation=linked_donation,
            status__in=ItemRequest.ACTIVE_STATUSES,
        ).exists():
            messages.info(
                request,
                'You already have an active request for this item. Please track it in your dashboard.',
            )
            return redirect('accounts:dashboard')

    profile = getattr(request.user, 'profile', None)
    initial = {}
    if linked_donation is not None:
        initial = {
            'requested_item': linked_donation.title,
            'category': linked_donation.category_id,
            'city': linked_donation.city,
            'quantity_required': 1,
        }
    elif profile and profile.city:
        initial = {'city': profile.city}

    if request.method == 'POST':
        form = ItemRequestForm(
            request.POST,
            requester=request.user,
            linked_donation=linked_donation,
        )
        if form.is_valid():
            item_request = form.save(commit=False)
            # Server-side enforcement: requester is current user, status is always pending.
            item_request.requester = request.user
            item_request.donation = linked_donation
            item_request.status = ItemRequest.Status.PENDING
            item_request.save()
            RequestStatusHistory.objects.create(
                item_request=item_request,
                previous_status='',
                new_status=ItemRequest.Status.PENDING,
                note='Request submitted by community member.',
                changed_by=request.user,
            )

            # Compute potential matches for general requests (never auto-reserves/allocates)
            matches = []
            if linked_donation is None:
                matches = sync_matches_for_request(item_request)

            if matches:
                notify_user(
                    request.user,
                    'Potential Matching Items Found',
                    f'We found {len(matches)} potential approved donation(s) matching your request "{item_request.requested_item}".',
                    notification_type=Notification.Type.MATCH,
                    link_url=f'/requests/{item_request.pk}/matches/',
                )
            else:
                notify_user(
                    request.user,
                    'Request Submitted',
                    f'Your request for "{item_request.requested_item}" has been received and is Pending Review.',
                    notification_type=Notification.Type.REQUEST,
                    link_url='/accounts/dashboard/',
                )

            messages.success(
                request,
                'Your request has been submitted and is now Pending Review. '
                'You can track its progress anytime in your dashboard.',
            )
            if linked_donation is None and matches:
                return redirect('requests_app:matches', pk=item_request.pk)
            return redirect('accounts:dashboard')
    else:
        form = ItemRequestForm(
            initial=initial,
            requester=request.user,
            linked_donation=linked_donation,
        )

    return render(
        request,
        'requests_app/request_form.html',
        {'form': form, 'linked_donation': linked_donation},
    )


@login_required
def request_cancel_view(request, pk):
    item_request = get_object_or_404(ItemRequest, pk=pk, requester=request.user)

    if not item_request.can_user_cancel:
        messages.error(
            request,
            f'Only pending requests can be cancelled. This request is currently "{item_request.get_status_display()}".',
        )
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        item_request.status = ItemRequest.Status.CANCELLED
        item_request.save(update_fields=['status', 'updated_at'])
        messages.info(request, f'Your request for "{item_request.requested_item}" has been cancelled.')
        return redirect('accounts:dashboard')

    return render(request, 'requests_app/request_confirm_cancel.html', {'item_request': item_request})


@login_required
def request_matches_view(request, pk):
    """Display potential approved donation matches for the user's own request."""
    item_request = get_object_or_404(
        ItemRequest.objects.select_related('category'),
        pk=pk,
        requester=request.user,
    )
    matches = find_matching_donations_for_request(item_request, min_score=35, limit=8)
    return render(
        request,
        'requests_app/request_matches.html',
        {'item_request': item_request, 'matches': matches},
    )
