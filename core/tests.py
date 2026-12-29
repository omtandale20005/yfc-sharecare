import io
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import UserProfile
from core.models import ContactMessage
from donations.models import Category, Donation
from requests_app.models import ItemRequest

User = get_user_model()
TEMP_MEDIA_ROOT = tempfile.mkdtemp()


def make_test_image(name='item.png', size=(200, 200), fmt='PNG', color=(30, 90, 60)):
    buffer = io.BytesIO()
    image = Image.new('RGB', size, color=color)
    image.save(buffer, format=fmt)
    buffer.seek(0)
    content_type = f'image/{fmt.lower()}' if fmt != 'JPEG' else 'image/jpeg'
    return SimpleUploadedFile(name, buffer.read(), content_type=content_type)


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class YFCShareCarePhase1Tests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        call_command('seed_categories', verbosity=0)
        self.books_cat = Category.objects.get(name='Books & Education')
        self.clothes_cat = Category.objects.get(name='Clothes & Footwear')

        self.donor = User.objects.create_user(
            username='donor@example.com',
            email='donor@example.com',
            password='StrongPassword!123',
            first_name='Aarav Deshmukh',
        )
        UserProfile.objects.create(
            user=self.donor,
            full_name='Aarav Deshmukh',
            phone_number='+919876543210',
            city='Solapur',
            address='123 Private Lane, Solapur',
        )

        self.recipient = User.objects.create_user(
            username='recipient@example.com',
            email='recipient@example.com',
            password='StrongPassword!456',
            first_name='Meera Joshi',
        )
        UserProfile.objects.create(
            user=self.recipient,
            full_name='Meera Joshi',
            phone_number='+919800001122',
            city='Solapur',
            address='456 Quiet Street, Solapur',
        )

    def test_seed_categories_exact_eight_and_idempotent(self):
        self.assertEqual(Category.objects.count(), 8)
        call_command('seed_categories', verbosity=0)
        self.assertEqual(Category.objects.count(), 8)

    def test_public_pages_render_ok(self):
        for url_name in ('core:home', 'core:how_it_works', 'core:about', 'core:contact', 'donations:explore', 'accounts:login', 'accounts:register'):
            response = self.client.get(reverse(url_name))
            self.assertEqual(response.status_code, 200, f'Failed loading {url_name}')

    def test_homepage_shows_real_zero_stats_initially(self):
        response = self.client.get(reverse('core:home'))
        self.assertContains(response, 'Your Unused Things Can Change Someone')
        self.assertContains(response, 'No approved donations are listed yet')
        self.assertEqual(response.context['stats']['available_now'], 0)
        self.assertEqual(response.context['stats']['completed'], 0)

    def test_protected_routes_require_login(self):
        for url_name in ('accounts:dashboard', 'accounts:edit_profile', 'donations:donate', 'requests_app:create'):
            response = self.client.get(reverse(url_name))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse('accounts:login'), response.url)

    def test_registration_login_and_post_logout(self):
        client = Client()
        response = client.post(
            reverse('accounts:register'),
            {
                'full_name': 'Priya Kulkarni',
                'email': 'Priya@Example.com',
                'phone_number': '+91 91234 56789',
                'city': 'Solapur',
                'address': 'Near Park Chowk',
                'password': 'SafePassword!99',
                'confirm_password': 'SafePassword!99',
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.filter(email='priya@example.com').exists())
        self.assertEqual(UserProfile.objects.get(user__email='priya@example.com').city, 'Solapur')

        # Logout via GET is rejected (405)
        self.assertEqual(client.get(reverse('accounts:logout')).status_code, 405)
        # Logout via POST works
        logout_resp = client.post(reverse('accounts:logout'))
        self.assertEqual(logout_resp.status_code, 302)

        # Login with case-insensitive email
        login_resp = client.post(
            reverse('accounts:login'),
            {'email': 'PRIYA@example.com', 'password': 'SafePassword!99'},
        )
        self.assertRedirects(login_resp, reverse('accounts:dashboard'))

    def test_donation_upload_validation_and_forced_pending_status(self):
        self.client.force_login(self.donor)

        # Reject fake disguised file
        bad_file = SimpleUploadedFile('malware.jpg', b'not an image at all', content_type='image/jpeg')
        resp_bad = self.client.post(
            reverse('donations:donate'),
            {
                'title': 'Fake Photo Item',
                'category': self.books_cat.id,
                'condition': Donation.Condition.GOOD,
                'quantity': 1,
                'city': 'Solapur',
                'description': 'A detailed description of this test donation item.',
                'image': bad_file,
            },
        )
        self.assertEqual(resp_bad.status_code, 200)
        self.assertContains(resp_bad, 'Upload a valid image')
        self.assertEqual(Donation.objects.count(), 0)

        # Reject disallowed image format (e.g., GIF)
        gif_resp = self.client.post(
            reverse('donations:donate'),
            {
                'title': 'GIF Photo Item',
                'category': self.books_cat.id,
                'condition': Donation.Condition.GOOD,
                'quantity': 1,
                'city': 'Solapur',
                'description': 'A detailed description of this test donation item.',
                'image': make_test_image('anim.gif', fmt='GIF'),
            },
        )
        self.assertEqual(gif_resp.status_code, 200)
        self.assertContains(gif_resp, 'Unsupported image format')
        self.assertEqual(Donation.objects.count(), 0)

        # Valid upload + attempt to spoof status='approved'
        resp_ok = self.client.post(
            reverse('donations:donate'),
            {
                'title': 'NCERT Class 10 Books',
                'category': self.books_cat.id,
                'condition': Donation.Condition.LIKE_NEW,
                'quantity': 2,
                'city': 'Solapur',
                'description': 'Complete set of Class 10 NCERT textbooks in very clean condition.',
                'additional_info': 'Available on weekends.',
                'image': make_test_image('books.png'),
                'status': 'approved',
            },
        )
        self.assertRedirects(resp_ok, reverse('accounts:dashboard'))
        donation = Donation.objects.get(title='NCERT Class 10 Books')
        self.assertEqual(donation.status, Donation.Status.PENDING)
        self.assertEqual(donation.donor, self.donor)

        # Hidden publicly while pending
        explore_resp = self.client.get(reverse('donations:explore'))
        self.assertNotContains(explore_resp, 'NCERT Class 10 Books')

        # Other user gets 404 on pending item detail
        self.client.force_login(self.recipient)
        self.assertEqual(self.client.get(reverse('donations:detail', args=[donation.pk])).status_code, 404)

    def test_privacy_and_filters_on_approved_donation(self):
        donation = Donation.objects.create(
            donor=self.donor,
            title='Winter School Jacket',
            category=self.clothes_cat,
            description='Warm navy blue jacket suitable for a teenager.',
            image=make_test_image('jacket.jpg', fmt='JPEG'),
            condition=Donation.Condition.GOOD,
            quantity=1,
            city='Solapur',
            status=Donation.Status.APPROVED,
        )

        # Public explore & detail must NEVER expose donor phone/email/address
        explore_resp = self.client.get(reverse('donations:explore'), {'q': 'Jacket', 'city': 'Solapur'})
        self.assertContains(explore_resp, 'Winter School Jacket')
        self.assertNotContains(explore_resp, '+919876543210')
        self.assertNotContains(explore_resp, 'donor@example.com')
        self.assertNotContains(explore_resp, '123 Private Lane')

        detail_resp = self.client.get(reverse('donations:detail', args=[donation.pk]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertNotContains(detail_resp, '+919876543210')
        self.assertNotContains(detail_resp, 'donor@example.com')
        self.assertNotContains(detail_resp, '123 Private Lane')

        # Category filter excludes non-matching category
        filtered_resp = self.client.get(reverse('donations:explore'), {'category': self.books_cat.slug})
        self.assertNotContains(filtered_resp, 'Winter School Jacket')

    def test_edit_withdraw_authorization(self):
        donation = Donation.objects.create(
            donor=self.donor,
            title='Study Chair',
            category=self.books_cat,
            description='Sturdy wooden study chair with no damage.',
            image=make_test_image('chair.png'),
            condition=Donation.Condition.GOOD,
            quantity=1,
            city='Solapur',
            status=Donation.Status.PENDING,
        )

        # Another user cannot edit or withdraw donor's pending item
        self.client.force_login(self.recipient)
        self.assertEqual(self.client.get(reverse('donations:edit', args=[donation.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('donations:withdraw', args=[donation.pk])).status_code, 404)

        # Owner can withdraw
        self.client.force_login(self.donor)
        withdraw_resp = self.client.post(reverse('donations:withdraw', args=[donation.pk]))
        self.assertRedirects(withdraw_resp, reverse('accounts:dashboard'))
        donation.refresh_from_db()
        self.assertEqual(donation.status, Donation.Status.WITHDRAWN)

        # Withdrawn item cannot be edited
        edit_after = self.client.get(reverse('donations:edit', args=[donation.pk]))
        self.assertRedirects(edit_after, reverse('accounts:dashboard'))

    def test_request_workflow_and_duplicate_prevention(self):
        donation = Donation.objects.create(
            donor=self.donor,
            title='Physics Lab Manual',
            category=self.books_cat,
            description='Unused physics practical handbook for Class 12.',
            image=make_test_image('manual.png'),
            condition=Donation.Condition.NEW,
            quantity=1,
            city='Solapur',
            status=Donation.Status.APPROVED,
        )

        # Donor cannot request their own donation
        self.client.force_login(self.donor)
        own_resp = self.client.get(reverse('requests_app:create_for_donation', args=[donation.pk]))
        self.assertRedirects(own_resp, reverse('donations:detail', args=[donation.pk]))

        # Recipient submits request
        self.client.force_login(self.recipient)
        req_resp = self.client.post(
            reverse('requests_app:create_for_donation', args=[donation.pk]),
            {
                'requested_item': donation.title,
                'category': self.books_cat.id,
                'quantity_required': 1,
                'city': 'Solapur',
                'reason': 'Needed for upcoming Class 12 board practical examinations.',
                'additional_info': '',
            },
        )
        self.assertRedirects(req_resp, reverse('accounts:dashboard'))
        item_request = ItemRequest.objects.get(requester=self.recipient, donation=donation)
        self.assertEqual(item_request.status, ItemRequest.Status.PENDING)

        # Duplicate request for same donation blocked
        dup_resp = self.client.get(reverse('requests_app:create_for_donation', args=[donation.pk]))
        self.assertRedirects(dup_resp, reverse('accounts:dashboard'))
        self.assertEqual(ItemRequest.objects.filter(requester=self.recipient, donation=donation).count(), 1)

        # Cancel own pending request
        cancel_resp = self.client.post(reverse('requests_app:cancel', args=[item_request.pk]))
        self.assertRedirects(cancel_resp, reverse('accounts:dashboard'))
        item_request.refresh_from_db()
        self.assertEqual(item_request.status, ItemRequest.Status.CANCELLED)

    def test_contact_form_saves_to_database(self):
        response = self.client.post(
            reverse('core:contact'),
            {
                'name': 'Rohan Patil',
                'email': 'rohan@example.com',
                'phone': '+91 90000 12345',
                'subject': 'Book Drive Inquiry',
                'message': 'We would love to donate 20 school notebooks from our colony.',
            },
        )
        self.assertRedirects(response, reverse('core:contact'))
        self.assertEqual(ContactMessage.objects.count(), 1)
        self.assertEqual(ContactMessage.objects.first().subject, 'Book Drive Inquiry')
