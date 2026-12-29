import csv
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from donations.models import Donation
from notifications.models import Notification
from notifications.services import notify_user
from requests_app.models import ItemRequest
from .admin import log_audit
from .forms import VolunteerRegistrationForm, VolunteerTaskUpdateForm
from .models import DistributionRecord, VolunteerProfile, VolunteerTask


@login_required
def volunteer_register_view(request):
    existing = VolunteerProfile.objects.filter(user=request.user).first()
    if existing:
        return redirect('operations:volunteer_dashboard')

    profile = getattr(request.user, 'profile', None)
    initial = {
        'full_name': profile.full_name if profile else request.user.first_name,
        'phone_number': profile.phone_number if profile else '',
        'city': profile.city if profile else 'Solapur',
    }

    if request.method == 'POST':
        form = VolunteerRegistrationForm(request.POST)
        if form.is_valid():
            vol = form.save(commit=False)
            vol.user = request.user
            vol.status = VolunteerProfile.Status.PENDING
            vol.save()
            notify_user(
                request.user,
                'Volunteer Application Received',
                'Thank you for offering to volunteer with Youth For Change Foundation. Your application is pending review.',
                notification_type=Notification.Type.VOLUNTEER,
                link_url='/operations/volunteer/dashboard/',
            )
            messages.success(request, 'Your volunteer application has been submitted and is Pending Approval.')
            return redirect('operations:volunteer_dashboard')
    else:
        form = VolunteerRegistrationForm(initial=initial)

    return render(request, 'operations/volunteer_register.html', {'form': form})


@login_required
def volunteer_dashboard_view(request):
    volunteer = VolunteerProfile.objects.filter(user=request.user).first()
    if not volunteer:
        return redirect('operations:volunteer_register')

    tasks = (
        VolunteerTask.objects.filter(volunteer=volunteer)
        .select_related('distribution', 'distribution__donation')
        .order_by('-created_at')
    )
    distributions = (
        DistributionRecord.objects.filter(assigned_volunteer=volunteer)
        .select_related('donation', 'item_request')
        .order_by('-created_at')
    )

    context = {
        'volunteer': volunteer,
        'tasks': tasks,
        'distributions': distributions,
        'active_tasks_count': tasks.filter(status__in=[VolunteerTask.Status.ASSIGNED, VolunteerTask.Status.IN_PROGRESS]).count(),
        'completed_tasks_count': tasks.filter(status=VolunteerTask.Status.COMPLETED).count(),
    }
    return render(request, 'operations/volunteer_dashboard.html', context)


@login_required
def volunteer_task_update_view(request, pk):
    volunteer = get_object_or_404(VolunteerProfile, user=request.user, status=VolunteerProfile.Status.ACTIVE)
    task = get_object_or_404(VolunteerTask, pk=pk, volunteer=volunteer)

    if request.method == 'POST':
        form = VolunteerTaskUpdateForm(request.POST, instance=task)
        if form.is_valid():
            updated = form.save(commit=False)
            if updated.status == VolunteerTask.Status.COMPLETED and updated.completed_at is None:
                updated.completed_at = timezone.now()
            updated.save()
            log_audit(
                request.user,
                'VOLUNTEER_TASK_UPDATE',
                'VolunteerTask',
                updated.pk,
                f'Volunteer {volunteer.full_name} set task "{updated.title}" to {updated.get_status_display()}.',
            )
            messages.success(request, f'Task "{updated.title}" updated to {updated.get_status_display()}.')
            return redirect('operations:volunteer_dashboard')
    else:
        form = VolunteerTaskUpdateForm(instance=task)

    return render(request, 'operations/volunteer_task_update.html', {'form': form, 'task': task})


# ==========================================================================
# Admin CSV Export Reports (Staff-only; no private addresses/phones leaked)
# ==========================================================================
def export_donations_csv(request):
    response = HttpResponse(content_type='text/csv')
    stamp = datetime.now().strftime('%Y%m%d')
    response['Content-Disposition'] = f'attachment; filename="yfc_donations_{stamp}.csv"'
    writer = csv.writer(response)
    writer.writerow(['ID', 'Title', 'Category', 'Condition', 'Quantity', 'City', 'Status', 'AI Assisted', 'Created At', 'Approved At', 'Completed At'])
    for d in Donation.objects.select_related('category').order_by('-created_at'):
        writer.writerow([
            d.pk,
            d.title,
            d.category.name,
            d.get_condition_display(),
            d.quantity,
            d.city,
            d.get_status_display(),
            'Yes' if d.ai_assisted else 'No',
            d.created_at.strftime('%Y-%m-%d %H:%M'),
            d.approved_at.strftime('%Y-%m-%d %H:%M') if d.approved_at else '',
            d.completed_at.strftime('%Y-%m-%d %H:%M') if d.completed_at else '',
        ])
    return response


def export_requests_csv(request):
    response = HttpResponse(content_type='text/csv')
    stamp = datetime.now().strftime('%Y%m%d')
    response['Content-Disposition'] = f'attachment; filename="yfc_requests_{stamp}.csv"'
    writer = csv.writer(response)
    writer.writerow(['ID', 'Requested Item', 'Category', 'Quantity Required', 'City', 'Status', 'Linked Donation ID', 'Created At'])
    for r in ItemRequest.objects.select_related('category').order_by('-created_at'):
        writer.writerow([
            r.pk,
            r.requested_item,
            r.category.name,
            r.quantity_required,
            r.city,
            r.get_status_display(),
            r.donation_id or '',
            r.created_at.strftime('%Y-%m-%d %H:%M'),
        ])
    return response


def export_distributions_csv(request):
    response = HttpResponse(content_type='text/csv')
    stamp = datetime.now().strftime('%Y%m%d')
    response['Content-Disposition'] = f'attachment; filename="yfc_distributions_{stamp}.csv"'
    writer = csv.writer(response)
    writer.writerow(['ID', 'Donation', 'Request', 'Assigned Volunteer', 'Collection Date', 'Distribution Date', 'Status', 'Handover Confirmed', 'Created At'])
    for rec in DistributionRecord.objects.select_related('donation', 'item_request', 'assigned_volunteer').order_by('-created_at'):
        writer.writerow([
            rec.pk,
            rec.donation.title,
            rec.item_request.requested_item if rec.item_request else '',
            rec.assigned_volunteer.full_name if rec.assigned_volunteer else '',
            rec.collection_date or '',
            rec.distribution_date or '',
            rec.get_status_display(),
            'Yes' if rec.handover_confirmed_by_admin else 'No',
            rec.created_at.strftime('%Y-%m-%d %H:%M'),
        ])
    return response
