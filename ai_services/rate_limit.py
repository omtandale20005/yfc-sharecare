from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse


def get_client_identifier(request):
    """Build a privacy-safe cache key identifier (prefer user ID over IP)."""
    if request.user.is_authenticated:
        return f'user:{request.user.pk}'
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    ip = forwarded.split(',')[0].strip() if forwarded else request.META.get('REMOTE_ADDR', 'unknown')
    return f'ip:{ip}'


def rate_limit_ai(bucket='default', max_requests=None, window_seconds=None):
    """Simple cache-backed rate limiter decorator for AI endpoints."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            limit = max_requests if max_requests is not None else getattr(settings, 'AI_RATE_LIMIT_MAX_REQUESTS', 15)
            window = window_seconds if window_seconds is not None else getattr(settings, 'AI_RATE_LIMIT_WINDOW_SECONDS', 60)

            ident = get_client_identifier(request)
            cache_key = f'yfc_ai_rl:{bucket}:{ident}'

            current = cache.get(cache_key)
            if current is None:
                cache.set(cache_key, 1, timeout=window)
            elif current >= limit:
                return JsonResponse(
                    {
                        'ok': False,
                        'error': (
                            'Too many AI requests in a short time. '
                            'Please wait a minute and try again, or continue filling the form manually.'
                        ),
                        'rate_limited': True,
                    },
                    status=429,
                    headers={'Retry-After': str(window)},
                )
            else:
                try:
                    cache.incr(cache_key)
                except ValueError:
                    cache.set(cache_key, current + 1, timeout=window)

            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator
