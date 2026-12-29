import json

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.shortcuts import redirect, render

from donations.models import Category, Donation
from operations.models import VolunteerProfile
from requests_app.models import ItemRequest
from .forms import ContactForm

User = get_user_model()


def home_view(request):
    categories = (
        Category.objects.filter(is_active=True)
        .annotate(
            approved_count=Count(
                'donations',
                filter=Q(donations__status__in=Donation.PUBLIC_AVAILABLE_STATUSES),
            )
        )
        .order_by('display_order', 'name')
    )

    featured_donations = (
        Donation.objects.filter(status__in=Donation.PUBLIC_AVAILABLE_STATUSES)
        .select_related('category')
        .order_by('-approved_at', '-created_at')[:6]
    )

    # Real database statistics only (zero fabricated numbers)
    approved_count = Donation.objects.filter(status__in=Donation.PUBLIC_AVAILABLE_STATUSES).count()
    completed_count = Donation.objects.filter(status__in=Donation.DISTRIBUTED_STATUSES).count()
    total_shared_count = approved_count + completed_count
    cities_count = (
        Donation.objects.filter(status__in=Donation.PUBLIC_VISIBLE_STATUSES)
        .exclude(city='')
        .values_list('city', flat=True)
        .distinct()
        .count()
    )
    requests_count = ItemRequest.objects.exclude(status=ItemRequest.Status.CANCELLED).count()
    community_members_count = User.objects.filter(is_active=True, is_staff=False).count()

    context = {
        'categories': categories,
        'featured_donations': featured_donations,
        'stats': {
            'available_now': approved_count,
            'completed': completed_count,
            'total_shared': total_shared_count,
            'cities_reached': cities_count,
            'requests_received': requests_count,
            'community_members': community_members_count,
        },
    }
    return render(request, 'pages/home.html', context)


def how_it_works_view(request):
    return render(request, 'pages/how_it_works.html')


def about_view(request):
    stats = {
        'available_now': Donation.objects.filter(status__in=Donation.PUBLIC_AVAILABLE_STATUSES).count(),
        'completed': Donation.objects.filter(status__in=Donation.DISTRIBUTED_STATUSES).count(),
        'categories': Category.objects.filter(is_active=True).count(),
    }
    return render(request, 'pages/about.html', {'stats': stats})


def impact_dashboard_view(request):
    """Public Impact & Analytics Dashboard built 100% from real database records."""
    total_donations = Donation.objects.exclude(status=Donation.Status.WITHDRAWN).count()
    total_distributed = Donation.objects.filter(status__in=Donation.DISTRIBUTED_STATUSES).count()
    total_successful_requests = ItemRequest.objects.filter(status__in=ItemRequest.COMPLETED_STATUSES).count()
    total_registered_donors = User.objects.filter(donations__isnull=False).distinct().count()
    beneficiaries_served = (
        ItemRequest.objects.filter(status__in=ItemRequest.COMPLETED_STATUSES)
        .values('requester')
        .distinct()
        .count()
    )
    active_volunteers = VolunteerProfile.objects.filter(status=VolunteerProfile.Status.ACTIVE).count()

    # Category-wise stats
    category_stats_qs = (
        Category.objects.filter(is_active=True)
        .annotate(total_count=Count('donations', filter=~Q(donations__status=Donation.Status.WITHDRAWN)))
        .order_by('-total_count', 'display_order')
    )
    max_cat = max([c.total_count for c in category_stats_qs] + [1])
    category_stats = [
        {
            'name': c.name,
            'count': c.total_count,
            'pct': round((c.total_count / max_cat) * 100) if c.total_count else 0,
        }
        for c in category_stats_qs
    ]

    # Monthly donation activity
    monthly_qs = (
        Donation.objects.exclude(status=Donation.Status.WITHDRAWN)
        .annotate(month=TruncMonth('created_at'))
        .values('month')
        .annotate(total=Count('id'))
        .order_by('month')
    )
    monthly_list = list(monthly_qs)[-6:]
    max_month = max([m['total'] for m in monthly_list] + [1])
    monthly_stats = [
        {
            'label': m['month'].strftime('%b %Y') if m['month'] else 'Unknown',
            'count': m['total'],
            'pct': round((m['total'] / max_month) * 100) if m['total'] else 0,
        }
        for m in monthly_list
    ]

    # City-wise activity (top 8 cities)
    city_qs = (
        Donation.objects.exclude(status=Donation.Status.WITHDRAWN)
        .exclude(city='')
        .values('city')
        .annotate(total=Count('id'))
        .order_by('-total', 'city')[:8]
    )
    max_city = max([c['total'] for c in city_qs] + [1])
    city_stats = [
        {
            'city': c['city'],
            'count': c['total'],
            'pct': round((c['total'] / max_city) * 100) if c['total'] else 0,
        }
        for c in city_qs
    ]

    context = {
        'stats': {
            'total_donations': total_donations,
            'total_distributed': total_distributed,
            'total_successful_requests': total_successful_requests,
            'total_registered_donors': total_registered_donors,
            'beneficiaries_served': beneficiaries_served,
            'active_volunteers': active_volunteers,
        },
        'category_stats': category_stats,
        'monthly_stats': monthly_stats,
        'city_stats': city_stats,
    }
    return render(request, 'pages/impact.html', context)


def contact_view(request):
    initial = {}
    if request.user.is_authenticated:
        profile = getattr(request.user, 'profile', None)
        initial = {
            'name': profile.full_name if profile else request.user.first_name,
            'email': request.user.email,
            'phone': profile.phone_number if profile else '',
        }

    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                'Thank you for reaching out to Youth For Change Foundation. '
                'Your message has been received and our team will review it soon.',
            )
            return redirect('core:contact')
    else:
        form = ContactForm(initial=initial)

    return render(request, 'pages/contact.html', {'form': form})


# ==========================================================================
# PWA Endpoints (Manifest, Service Worker at root scope, Offline Fallback)
# ==========================================================================
def manifest_view(request):
    manifest = {
        'name': 'YFC ShareCare — Youth For Change Foundation',
        'short_name': 'YFC ShareCare',
        'description': "Give What You Don't Need. Get What You Truly Need. Free community donation platform in Solapur.",
        'start_url': '/',
        'scope': '/',
        'display': 'standalone',
        'background_color': '#f6f8f6',
        'theme_color': '#133a2b',
        'orientation': 'portrait-primary',
        'icons': [
            {
                'src': '/static/icons/icon-192.png',
                'sizes': '192x192',
                'type': 'image/png',
                'purpose': 'any',
            },
            {
                'src': '/static/icons/icon-512.png',
                'sizes': '512x512',
                'type': 'image/png',
                'purpose': 'any',
            },
            {
                'src': '/static/icons/icon-maskable-512.png',
                'sizes': '512x512',
                'type': 'image/png',
                'purpose': 'maskable',
            },
        ],
    }
    return HttpResponse(json.dumps(manifest), content_type='application/manifest+json')


def service_worker_view(request):
    sw_js = """
const CACHE_NAME = 'yfc-sharecare-v3';
const OFFLINE_URL = '/offline/';
const PRECACHE_URLS = [
  OFFLINE_URL,
  '/static/css/styles.css',
  '/static/js/main.js',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE_URLS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;

  // Never cache private dashboards, admin, or API endpoints
  if (url.pathname.startsWith('/admin') || url.pathname.startsWith('/accounts') || url.pathname.startsWith('/ai') || url.pathname.startsWith('/notifications') || url.pathname.startsWith('/operations')) {
    return;
  }

  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(event.request).then((cached) => cached || fetch(event.request))
    );
    return;
  }

  if (event.request.mode === 'navigate') {
    event.respondWith(
      fetch(event.request).catch(() => caches.match(OFFLINE_URL))
    );
  }
});
""".strip()
    return HttpResponse(sw_js, content_type='application/javascript')


def offline_view(request):
    return render(request, 'pwa/offline.html')
