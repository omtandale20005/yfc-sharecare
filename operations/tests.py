import io
import json
import shutil
import tempfile
from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import UserProfile, VerificationLog
from donations.models import Category, Donation, DonationStatusHistory
from notifications.models import Notification
from operations.models import AuditLog, DistributionRecord, VolunteerProfile, VolunteerTask
from requests_app.models import ItemRequest, RequestStatusHistory

User = get_user_model()
TEMP_MEDIA_ROOT = tempfile.mkdtemp()


def make_photo(name='item.png', size=(160, 160)):
    buf = io.BytesIO()
    Image.new('RGB', size, color=(20, 80, 50)).save(buf, format='PNG')
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type='image/png')


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class YFCShareCarePhase3E2ETests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        call_command('seed_categories', verbosity=0)
        self.books_cat = Category.objects.get(slug='books-education')

        self.admin = User.objects.create_superuser(
            username='yfcadmin@example.com',
            email='yfcadmin@example.com',
            password='AdminPassword!999',
        )
        self.donor = User.objects.create_user(
            username='e2edonor@example.com',
            email='e2edonor@example.com',
            password='DonorPassword!123',
            first_name='Kiran Joshi',
        )
        self.donor_profile = UserProfile.objects.create(
            user=self.donor,
            full_name='Kiran Joshi',
            phone_number='+919900112233',
            city='Solapur',
            address='Private Donor Home, Solapur',
        )
        self.beneficiary = User.objects.create_user(
            username='e2ebenef@example.com',
            email='e2ebenef@example.com',
            password='BenefPassword!456',
            first_name='Sneha Kulkarni',
        )
        self.benef_profile = UserProfile.objects.create(
            user=self.beneficiary,
            full_name='Sneha Kulkarni',
            phone_number='+919900445566',
            city='Solapur',
            address='Private Beneficiary Home, Solapur',
        )
        self.volunteer_user = User.objects.create_user(
            username='e2evol@example.com',
            email='e2evol@example.com',
            password='VolPassword!789',
            first_name='Omkar Shinde',
        )
        UserProfile.objects.create(
            user=self.volunteer_user,
            full_name='Omkar Shinde',
            phone_number='+919900778899',
            city='Solapur',
        )

    def test_verification_workflow_and_privacy(self):
        self.client.force_login(self.donor)
        resp = self.client.post(reverse('accounts:verification'))
        self.assertRedirects(resp, reverse('accounts:verification'))
        self.donor_profile.refresh_from_db()
        self.assertEqual(self.donor_profile.verification_status, UserProfile.VerificationStatus.PENDING)
        self.assertEqual(VerificationLog.objects.filter(profile=self.donor_profile).count(), 1)
        self.assertTrue(Notification.objects.filter(recipient=self.donor, notification_type='verification').exists())

        # Admin approves via changelist action
        self.client.force_login(self.admin)
        self.client.post(
            reverse('admin:accounts_userprofile_changelist'),
            {'action': 'approve_verification', '_selected_action': [self.donor_profile.pk]},
        )
        self.donor_profile.refresh_from_db()
        self.assertEqual(self.donor_profile.verification_status, UserProfile.VerificationStatus.VERIFIED)
        self.assertTrue(AuditLog.objects.filter(action='VERIFY_USER').exists())

    def test_full_end_to_end_donor_beneficiary_volunteer_admin_journey(self):
        # A. Donor submits donation -> initial history + notification
        self.client.force_login(self.donor)
        self.client.post(
            reverse('donations:donate'),
            {
                'title': 'Complete Class 10 Books Set',
                'category': self.books_cat.id,
                'condition': Donation.Condition.GOOD,
                'quantity': 2,
                'city': 'Solapur',
                'keywords': 'school books, textbooks, ncert',
                'description': 'Clean set of Class 10 science and maths textbooks.',
                'image': make_photo('class10.png'),
            },
        )
        donation = Donation.objects.get(title='Complete Class 10 Books Set')
        self.assertEqual(donation.status, Donation.Status.PENDING)
        self.assertEqual(DonationStatusHistory.objects.filter(donation=donation).count(), 1)
        self.assertTrue(Notification.objects.filter(recipient=self.donor, notification_type='donation').exists())

        # D. Admin approves donation -> public & donor notified
        self.client.force_login(self.admin)
        self.client.post(
            reverse('admin:donations_donation_changelist'),
            {'action': 'approve_donations', '_selected_action': [donation.pk]},
        )
        donation.refresh_from_db()
        self.assertEqual(donation.status, Donation.Status.APPROVED)

        # B. Beneficiary submits general request -> matches found & notified
        self.client.force_login(self.beneficiary)
        req_resp = self.client.post(
            reverse('requests_app:create'),
            {
                'requested_item': 'Class 10 school books',
                'category': self.books_cat.id,
                'quantity_required': 1,
                'city': 'Solapur',
                'reason': 'Needed for upcoming board exams this academic year.',
                'additional_info': '',
            },
        )
        item_request = ItemRequest.objects.get(requester=self.beneficiary)
        self.assertRedirects(req_resp, reverse('requests_app:matches', args=[item_request.pk]))
        self.assertEqual(RequestStatusHistory.objects.filter(item_request=item_request).count(), 1)
        self.assertTrue(Notification.objects.filter(recipient=self.beneficiary, notification_type='match').exists())

        # C. Volunteer registers -> Admin approves -> Task assigned -> Volunteer completes
        self.client.force_login(self.volunteer_user)
        self.client.post(
            reverse('operations:volunteer_register'),
            {
                'full_name': 'Omkar Shinde',
                'phone_number': '+919900778899',
                'city': 'Solapur',
                'role': VolunteerProfile.Role.COLLECTOR,
                'availability_notes': 'Weekends',
                'skills_notes': 'Two-wheeler available',
            },
        )
        vol = VolunteerProfile.objects.get(user=self.volunteer_user)
        self.assertEqual(vol.status, VolunteerProfile.Status.PENDING)

        self.client.force_login(self.admin)
        self.client.post(
            reverse('admin:operations_volunteerprofile_changelist'),
            {'action': 'approve_volunteers', '_selected_action': [vol.pk]},
        )
        vol.refresh_from_db()
        self.assertEqual(vol.status, VolunteerProfile.Status.ACTIVE)

        # Admin creates DistributionRecord & assigns VolunteerTask
        dist = DistributionRecord.objects.create(
            donation=donation,
            item_request=item_request,
            assigned_volunteer=vol,
            collection_date=date.today(),
            distribution_date=date.today(),
            status=DistributionRecord.Status.SCHEDULED,
            created_by=self.admin,
        )
        task = VolunteerTask.objects.create(
            volunteer=vol,
            distribution=dist,
            task_type=VolunteerTask.TaskType.COLLECTION,
            title='Collect Class 10 Books Set',
            due_date=date.today(),
        )

        # Volunteer updates task to Completed
        self.client.force_login(self.volunteer_user)
        self.client.post(
            reverse('operations:volunteer_task_update', args=[task.pk]),
            {'status': VolunteerTask.Status.COMPLETED, 'completion_notes': 'Books collected safely.'},
        )
        task.refresh_from_db()
        self.assertEqual(task.status, VolunteerTask.Status.COMPLETED)

        # Admin marks Collected & Confirms Handover Completed
        self.client.force_login(self.admin)
        self.client.post(
            reverse('admin:operations_distributionrecord_changelist'),
            {'action': 'mark_collected', '_selected_action': [dist.pk]},
        )
        self.client.post(
            reverse('admin:operations_distributionrecord_changelist'),
            {'action': 'confirm_handover_completed', '_selected_action': [dist.pk]},
        )
        dist.refresh_from_db()
        donation.refresh_from_db()
        item_request.refresh_from_db()
        self.assertTrue(dist.handover_confirmed_by_admin)
        self.assertEqual(donation.status, Donation.Status.COMPLETED)
        self.assertEqual(item_request.status, ItemRequest.Status.COMPLETED)

        # Impact dashboard reflects exact real database records
        impact_resp = self.client.get(reverse('core:impact'))
        self.assertEqual(impact_resp.status_code, 200)
        self.assertEqual(impact_resp.context['stats']['total_donations'], 1)
        self.assertEqual(impact_resp.context['stats']['total_distributed'], 1)
        self.assertEqual(impact_resp.context['stats']['total_successful_requests'], 1)
        self.assertEqual(impact_resp.context['stats']['active_volunteers'], 1)

        # CSV export works for staff and hides private addresses/phones
        csv_resp = self.client.get(reverse('export_donations_csv'))
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn('Complete Class 10 Books Set', csv_resp.content.decode('utf-8'))
        self.assertNotIn('+919900112233', csv_resp.content.decode('utf-8'))
        self.assertNotIn('Private Donor Home', csv_resp.content.decode('utf-8'))

        # Non-staff blocked from CSV export
        self.client.force_login(self.donor)
        self.assertEqual(self.client.get(reverse('export_donations_csv')).status_code, 302)

    def test_pwa_manifest_service_worker_and_offline(self):
        manifest_resp = self.client.get(reverse('core:manifest'))
        self.assertEqual(manifest_resp.status_code, 200)
        self.assertEqual(manifest_resp['Content-Type'], 'application/manifest+json')
        manifest_data = json.loads(manifest_resp.content.decode('utf-8'))
        self.assertEqual(manifest_data['short_name'], 'YFC ShareCare')
        self.assertGreaterEqual(len(manifest_data['icons']), 2)

        sw_resp = self.client.get(reverse('core:sw'))
        self.assertEqual(sw_resp.status_code, 200)
        self.assertIn('yfc-sharecare', sw_resp.content.decode('utf-8'))

        offline_resp = self.client.get(reverse('core:offline'))
        self.assertEqual(offline_resp.status_code, 200)
        self.assertContains(offline_resp, 'Currently Offline')

    def test_multilingual_switching_en_mr_hi(self):
        # Marathi
        self.client.post(reverse('set_language'), {'language': 'mr', 'next': reverse('core:home')})
        mr_home = self.client.get(reverse('core:home'))
        self.assertEqual(mr_home.status_code, 200)
        self.assertContains(mr_home, 'मुख्यपृष्ठ')

        # Hindi
        self.client.post(reverse('set_language'), {'language': 'hi', 'next': reverse('core:home')})
        hi_home = self.client.get(reverse('core:home'))
        self.assertEqual(hi_home.status_code, 200)
        self.assertContains(hi_home, 'होम')

    def test_notification_centre_and_isolation(self):
        n1 = Notification.objects.create(recipient=self.donor, title='Hello Donor', message='Test message 1')
        n2 = Notification.objects.create(recipient=self.beneficiary, title='Hello Benef', message='Test message 2')

        self.client.force_login(self.donor)
        list_resp = self.client.get(reverse('notifications:list'))
        self.assertContains(list_resp, 'Hello Donor')
        self.assertNotContains(list_resp, 'Hello Benef')

        # Cannot mark another user's notification read
        self.assertEqual(self.client.post(reverse('notifications:mark_read', args=[n2.pk])).status_code, 404)

        # Mark all read for donor
        self.client.post(reverse('notifications:mark_all_read'))
        n1.refresh_from_db()
        n2.refresh_from_db()
        self.assertTrue(n1.is_read)
        self.assertFalse(n2.is_read)
