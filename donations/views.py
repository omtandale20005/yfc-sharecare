from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from ai_services.smart_search import expand_query_terms
from notifications.models import Notification
from notifications.services import notify_user
from requests_app.models import ItemRequest
from .forms import DonationForm
from .models import Category, Donation, DonationStatusHistory


def explore_donations_view(request):
    search_query = request.GET.get('q', '').strip()
    selected_category = request.GET.get('category', '').strip()
    selected_city = request.GET.get('city', '').strip()
    selected_condition = request.GET.get('condition', '').strip()
    selected_availability = request.GET.get('availability', 'available').strip().lower()
    selected_sort = request.GET.get('sort', 'newest').strip().lower()

    allowed_availability = {'available', 'completed', 'all'}
    if selected_availability not in allowed_availability:
        selected_availability = 'available'

    if selected_availability == 'available':
        queryset = Donation.objects.filter(status__in=Donation.PUBLIC_AVAILABLE_STATUSES)
    elif selected_availability == 'completed':
        queryset = Donation.objects.filter(status__in=Donation.DISTRIBUTED_STATUSES)
    else:
        queryset = Donation.objects.filter(status__in=Donation.PUBLIC_VISIBLE_STATUSES)

    queryset = queryset.select_related('category')

    # Smart keyword expansion search
    core_terms = []
    expanded_terms = []
    if search_query:
        core_terms, expanded_terms = expand_query_terms(search_query)
        search_q = (
            Q(title__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(keywords__icontains=search_query)
            | Q(category__name__icontains=search_query)
            | Q(city__icontains=search_query)
        )
        for term in core_terms + expanded_terms:
            search_q |= (
                Q(title__icontains=term)
                | Q(description__icontains=term)
                | Q(keywords__icontains=term)
                | Q(category__name__icontains=term)
            )
        queryset = queryset.filter(search_q).distinct()

    if selected_category:
        queryset = queryset.filter(category__slug=selected_category)

    if selected_city:
        queryset = queryset.filter(city__icontains=selected_city)

    valid_conditions = {choice[0] for choice in Donation.Condition.choices}
    if selected_condition in valid_conditions:
        queryset = queryset.filter(condition=selected_condition)
    else:
        selected_condition = ''

    # Sorting
    if selected_sort == 'oldest':
        queryset = queryset.order_by('created_at')
    elif selected_sort == 'quantity':
        queryset = queryset.order_by('-quantity', '-approved_at', '-created_at')
    else:
        selected_sort = 'newest'
        queryset = queryset.order_by('-approved_at', '-created_at')

    categories = Category.objects.filter(is_active=True)
    cities = (
        Donation.objects.filter(status__in=[Donation.Status.APPROVED, Donation.Status.COMPLETED])
        .exclude(city='')
        .values_list('city', flat=True)
        .distinct()
        .order_by('city')
    )

    paginator = Paginator(queryset, 12)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # Preserve filter query params across pagination links
    query_params = request.GET.copy()
    query_params.pop('page', None)

    context = {
        'page_obj': page_obj,
        'donations': page_obj.object_list,
        'categories': categories,
        'cities': cities,
        'conditions': Donation.Condition.choices,
        'search_query': search_query,
        'expanded_terms': expanded_terms[:8],
        'selected_category': selected_category,
        'selected_city': selected_city,
        'selected_condition': selected_condition,
        'selected_availability': selected_availability,
        'selected_sort': selected_sort,
        'query_string': query_params.urlencode(),
        'total_results': paginator.count,
        'has_filters': bool(
            search_query
            or selected_category
            or selected_city
            or selected_condition
            or selected_availability != 'available'
            or selected_sort != 'newest'
        ),
    }
    return render(request, 'donations/explore.html', context)


def donation_detail_view(request, pk):
    donation = get_object_or_404(Donation.objects.select_related('category'), pk=pk)

    is_owner = request.user.is_authenticated and donation.donor_id == request.user.id
    is_staff = request.user.is_authenticated and request.user.is_staff

    # Only approved/available donations are public. Owners/staff can view non-public items.
    if donation.status not in Donation.PUBLIC_AVAILABLE_STATUSES and not (is_owner or is_staff):
        raise Http404('This donation is not publicly available.')

    already_requested = False
    if request.user.is_authenticated and not is_owner:
        already_requested = ItemRequest.objects.filter(
            requester=request.user,
            donation=donation,
            status__in=ItemRequest.ACTIVE_STATUSES,
        ).exists()

    related_donations = (
        Donation.objects.filter(
            status__in=Donation.PUBLIC_AVAILABLE_STATUSES,
            category=donation.category,
        )
        .exclude(pk=donation.pk)
        .select_related('category')[:3]
    )

    status_history = donation.status_history.order_by('-created_at') if (is_owner or is_staff) else []

    context = {
        'donation': donation,
        'is_owner': is_owner,
        'already_requested': already_requested,
        'related_donations': related_donations,
        'status_history': status_history,
    }
    return render(request, 'donations/donation_detail.html', context)


@login_required
def donate_create_view(request):
    profile = getattr(request.user, 'profile', None)
    initial = {'city': profile.city if profile and profile.city else 'Solapur'}

    if request.method == 'POST':
        form = DonationForm(request.POST, request.FILES)
        if form.is_valid():
            donation = form.save(commit=False)
            # Server-side enforcement: donor is current user, status is always pending.
            donation.donor = request.user
            donation.status = Donation.Status.PENDING
            donation.save()
            DonationStatusHistory.objects.create(
                donation=donation,
                previous_status='',
                new_status=Donation.Status.PENDING,
                note='Donation submitted by donor.',
                changed_by=request.user,
            )
            notify_user(
                request.user,
                'Donation Submitted',
                f'Your donation "{donation.title}" has been received and is Pending Approval.',
                notification_type=Notification.Type.DONATION,
                link_url=donation.get_absolute_url(),
            )
            messages.success(
                request,
                'Thank you for your generosity! Your donation has been submitted and is now Pending Approval. '
                'Once verified by our team, it will appear publicly on Explore Donations.',
            )
            return redirect('accounts:dashboard')
    else:
        form = DonationForm(initial=initial)

    return render(request, 'donations/donate_form.html', {'form': form, 'is_edit': False})


@login_required
def donation_edit_view(request, pk):
    donation = get_object_or_404(Donation, pk=pk, donor=request.user)

    if not donation.can_donor_modify:
        messages.error(
            request,
            f'Only pending donations can be edited. This item is currently "{donation.get_status_display()}".',
        )
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        form = DonationForm(request.POST, request.FILES, instance=donation)
        if form.is_valid():
            updated = form.save(commit=False)
            updated.donor = request.user
            updated.status = Donation.Status.PENDING
            updated.save()
            messages.success(request, 'Your pending donation has been updated.')
            return redirect('accounts:dashboard')
    else:
        form = DonationForm(instance=donation)

    return render(
        request,
        'donations/donate_form.html',
        {'form': form, 'is_edit': True, 'donation': donation},
    )


@login_required
def donation_withdraw_view(request, pk):
    donation = get_object_or_404(Donation, pk=pk, donor=request.user)

    if not donation.can_donor_modify:
        messages.error(
            request,
            f'Only pending donations can be withdrawn. This item is currently "{donation.get_status_display()}".',
        )
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        donation.status = Donation.Status.WITHDRAWN
        donation.save(update_fields=['status', 'updated_at'])
        messages.info(request, f'"{donation.title}" has been withdrawn from pending review.')
        return redirect('accounts:dashboard')

    return render(request, 'donations/donation_confirm_withdraw.html', {'donation': donation})
