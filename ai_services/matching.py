"""Smart Donor-Receiver Matching engine.

Never automatically allocates or reserves donations.
Produces scored, explainable potential matches for users and Foundation Admins.
"""

from django.db.models import Q

from donations.models import Donation
from requests_app.models import DonationMatch, ItemRequest
from .smart_search import expand_query_terms, tokenize


def score_donation_for_request(item_request, donation):
    """Compute (score_0_to_100, reasons_list) between an ItemRequest and a Donation."""
    if donation.status not in Donation.PUBLIC_AVAILABLE_STATUSES:
        return 0, []
    if donation.donor_id == item_request.requester_id:
        return 0, []

    score = 0
    reasons = []

    # 1. Category Match (up to 35 pts)
    if donation.category_id == item_request.category_id:
        score += 35
        reasons.append('Matching category')

    # 2. Item Name / Description / Keyword Overlap (up to 40 pts)
    req_core, req_expanded = expand_query_terms(
        f'{item_request.requested_item} {item_request.reason}'
    )
    req_title_tokens = set(tokenize(item_request.requested_item))
    don_tokens = set(
        tokenize(f'{donation.title} {donation.description} {donation.keywords} {donation.category.name}')
    )

    direct_title_hits = req_title_tokens & don_tokens
    direct_all_hits = set(req_core) & don_tokens
    synonym_hits = set(req_expanded) & don_tokens

    if direct_title_hits:
        pts = min(30, 12 * len(direct_title_hits))
        score += pts
        reasons.append(f'Title/keyword match ({", ".join(sorted(direct_title_hits)[:3])})')
    elif direct_all_hits:
        pts = min(24, 9 * len(direct_all_hits))
        score += pts
        reasons.append(f'Related keywords ({", ".join(sorted(direct_all_hits)[:3])})')

    if synonym_hits:
        score += min(10, 4 * len(synonym_hits))
        if not direct_title_hits and not direct_all_hits:
            reasons.append('Similar item type')

    # 3. Location / City Match (up to 15 pts)
    if item_request.city and donation.city:
        if item_request.city.strip().lower() == donation.city.strip().lower():
            score += 15
            reasons.append(f'Same city ({donation.city})')

    # 4. Quantity Compatibility (up to 10 pts)
    if donation.quantity >= item_request.quantity_required:
        score += 10
        reasons.append('Full quantity available')
    elif donation.quantity > 0:
        score += 5
        reasons.append(f'Partial quantity ({donation.quantity} available)')

    score = min(100, score)
    return score, reasons


def find_matching_donations_for_request(item_request, min_score=35, limit=6):
    """Return list of dicts {'donation', 'score', 'reasons'} ordered by score desc."""
    candidates = (
        Donation.objects.filter(status__in=Donation.PUBLIC_AVAILABLE_STATUSES)
        .exclude(donor_id=item_request.requester_id)
        .select_related('category')
    )

    # Pre-filter softly if request is linked or general
    req_core, req_expanded = expand_query_terms(item_request.requested_item)
    keyword_q = Q(category_id=item_request.category_id)
    for term in (req_core + req_expanded)[:12]:
        keyword_q |= Q(title__icontains=term) | Q(keywords__icontains=term) | Q(description__icontains=term)
    candidates = candidates.filter(keyword_q).distinct()

    results = []
    for donation in candidates:
        score, reasons = score_donation_for_request(item_request, donation)
        if score >= min_score:
            results.append({
                'donation': donation,
                'score': score,
                'reasons': reasons,
            })

    results.sort(key=lambda item: (-item['score'], -item['donation'].created_at.timestamp()))
    return results[:limit]


def sync_matches_for_request(item_request, min_score=35, limit=8):
    """Persist/update suggested DonationMatch records for admin review without auto-allocating."""
    if item_request.status not in ItemRequest.ACTIVE_STATUSES:
        return []

    matches = find_matching_donations_for_request(item_request, min_score=min_score, limit=limit)
    saved = []
    for entry in matches:
        obj, created = DonationMatch.objects.get_or_create(
            item_request=item_request,
            donation=entry['donation'],
            defaults={
                'match_score': entry['score'],
                'match_reasons': '; '.join(entry['reasons'])[:255],
                'status': DonationMatch.Status.SUGGESTED,
            },
        )
        if not created and obj.status == DonationMatch.Status.SUGGESTED:
            obj.match_score = entry['score']
            obj.match_reasons = '; '.join(entry['reasons'])[:255]
            obj.save(update_fields=['match_score', 'match_reasons', 'updated_at'])
        saved.append(obj)
    return saved


def refresh_all_potential_matches(min_score=35):
    """Scan all active requests and approved donations to refresh admin match queue."""
    active_requests = ItemRequest.objects.filter(
        status__in=ItemRequest.ACTIVE_STATUSES
    ).select_related('category')
    total_created_or_updated = 0
    for req in active_requests:
        total_created_or_updated += len(sync_matches_for_request(req, min_score=min_score))
    return total_created_or_updated
