from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Notification


@login_required
def notification_list_view(request):
    notifications = Notification.objects.filter(recipient=request.user).order_by('-created_at')[:100]
    unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
    return render(
        request,
        'notifications/list.html',
        {'notifications': notifications, 'unread_count': unread_count},
    )


@login_required
@require_POST
def mark_read_view(request, pk):
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notif.is_read = True
    notif.save(update_fields=['is_read'])
    return redirect('notifications:list')


@login_required
@require_POST
def mark_all_read_view(request):
    updated = Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    messages.success(request, f'Marked {updated} notification(s) as read.')
    return redirect('notifications:list')
