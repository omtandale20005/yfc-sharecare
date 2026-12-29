import io
import json
import shutil
import tempfile
import urllib.error
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import UserProfile
from donations.models import Category, Donation
from requests_app.models import DonationMatch, ItemRequest

User = get_user_model()
TEMP_MEDIA_ROOT = tempfile.mkdtemp()


def make_image(name='books.png', size=(200, 200), fmt='PNG'):
    buf = io.BytesIO()
    Image.new('RGB', size, color=(20, 70, 45)).save(buf, format=fmt)
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type=f'image/{fmt.lower()}')


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class YFCShareCarePhase2Tests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        cache.clear()
        call_command('seed_categories', verbosity=0)
        self.books_cat = Category.objects.get(slug='books-education')
        self.clothes_cat = Category.objects.get(slug='clothes-footwear')

        self.donor = User.objects.create_user(
            username='p2donor@example.com',
            email='p2donor@example.com',
            password='StrongPassword!123',
            first_name='Siddharth Rao',
        )
        UserProfile.objects.create(
            user=self.donor,
            full_name='Siddharth Rao',
            phone_number='+919988776655',
            city='Solapur',
            address='99 Secret Lane, Solapur',
        )

        self.requester = User.objects.create_user(
            username='p2req@example.com',
            email='p2req@example.com',
            password='StrongPassword!456',
            first_name='Ananya Patil',
        )
        UserProfile.objects.create(
            user=self.requester,
            full_name='Ananya Patil',
            phone_number='+919112233445',
            city='Solapur',
            address='101 Home Road, Solapur',
        )

        self.staff = User.objects.create_superuser(
            username='admin@example.com',
            email='admin@example.com',
            password='AdminPassword!789',
        )

    def test_image_analysis_fallback_multilingual(self):
        self.client.force_login(self.donor)

        for lang, expected_snippet in (
            ('en', 'Educational Books'),
            ('mr', 'शैक्षणिक पुस्तके'),
            ('hi', 'शैक्षणिक किताबें'),
        ):
            cache.clear()
            resp = self.client.post(
                reverse('ai_services:analyze_image'),
                {
                    'image': make_image('school_books.png'),
                    'language': lang,
                    'hint': 'school books',
                },
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertTrue(data['ok'])
            self.assertEqual(data['source'], 'fallback')
            self.assertEqual(data['language'], lang)
            self.assertEqual(data['category_slug'], 'books-education')
            self.assertIn(expected_snippet, data['title'])
            self.assertIn('confirmation', data['condition_note'].lower())

    @override_settings(AI_PROVIDER='gemini', GEMINI_API_KEY='test-env-key-not-real')
    @patch('ai_services.services._post_json')
    def test_image_analysis_external_ai_and_failure_fallback(self, mock_post_json):
        self.client.force_login(self.donor)

        # Mock valid Gemini vision response
        mock_post_json.return_value = {
            'candidates': [{
                'content': {
                    'parts': [{
                        'text': json.dumps({
                            'identified_item': 'School Textbooks',
                            'title': 'School Educational Books',
                            'category_slug': 'books-education',
                            'description': 'A collection of educational books available for donation.',
                            'suggested_condition': 'good',
                            'condition_note': 'Covers appear intact from the photo.',
                            'approximate_quantity': 4,
                            'keywords': ['books', 'textbooks', 'school', 'education'],
                            'is_relevant': True,
                            'relevance_note': 'Clearly shows educational books.',
                        }),
                    }],
                },
            }],
        }

        resp = self.client.post(
            reverse('ai_services:analyze_image'),
            {'image': make_image('photo1.png'), 'language': 'en'},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['source'], 'ai')
        self.assertEqual(data['title'], 'School Educational Books')
        self.assertEqual(data['approximate_quantity'], 4)
        self.assertIn('Requires donor confirmation', data['condition_note'])

        # Ensure donor personal info was NEVER sent in external API payload
        sent_payload = json.dumps(mock_post_json.call_args.args[1])
        self.assertNotIn('+919988776655', sent_payload)
        self.assertNotIn('99 Secret Lane', sent_payload)
        self.assertNotIn('p2donor@example.com', sent_payload)

        # Now simulate external API timeout/failure -> graceful fallback
        mock_post_json.side_effect = urllib.error.URLError('timeout')
        resp_fail = self.client.post(
            reverse('ai_services:analyze_image'),
            {'image': make_image('school_books_2.png'), 'language': 'en', 'hint': 'books'},
        )
        self.assertEqual(resp_fail.status_code, 200)
        fail_data = resp_fail.json()
        self.assertTrue(fail_data['ok'])
        self.assertEqual(fail_data['source'], 'fallback')
        self.assertIn('temporarily unavailable', fail_data['fallback_notice'].lower())

    def test_image_analysis_rejects_invalid_file(self):
        self.client.force_login(self.donor)
        bad_file = SimpleUploadedFile('fake.png', b'not an image', content_type='image/png')
        resp = self.client.post(reverse('ai_services:analyze_image'), {'image': bad_file})
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()['ok'])

    def test_smart_search_synonym_expansion_and_filters(self):
        available_book = Donation.objects.create(
            donor=self.donor,
            title='Class 10 Science Textbooks',
            category=self.books_cat,
            description='Clean NCERT science notes and workbook.',
            keywords='ncert, science, workbook',
            image=make_image('sci.png'),
            condition=Donation.Condition.LIKE_NEW,
            quantity=3,
            city='Solapur',
            status=Donation.Status.APPROVED,
        )
        Donation.objects.create(
            donor=self.donor,
            title='Old Cricket Bat',
            category=Category.objects.get(slug='sports-equipment'),
            description='Usable wooden cricket bat.',
            image=make_image('bat.png'),
            condition=Donation.Condition.USABLE,
            quantity=1,
            city='Pune',
            status=Donation.Status.COMPLETED,
        )

        # Searching "school study material" should discover Science Textbooks via smart synonyms
        resp = self.client.get(reverse('donations:explore'), {'q': 'school study material'})
        self.assertContains(resp, 'Class 10 Science Textbooks')
        self.assertNotContains(resp, 'Old Cricket Bat')

        # Availability=completed shows completed item
        resp_completed = self.client.get(reverse('donations:explore'), {'availability': 'completed'})
        self.assertContains(resp_completed, 'Old Cricket Bat')
        self.assertNotContains(resp_completed, available_book.title)

        # Availability=all + sort=quantity
        resp_all = self.client.get(reverse('donations:explore'), {'availability': 'all', 'sort': 'quantity'})
        self.assertContains(resp_all, 'Class 10 Science Textbooks')
        self.assertContains(resp_all, 'Old Cricket Bat')

    def test_smart_matching_and_dashboard_upgrade(self):
        donation = Donation.objects.create(
            donor=self.donor,
            title='Class 10 Mathematics Textbooks',
            category=self.books_cat,
            description='Complete mathematics and science study guides.',
            keywords='school books, class 10, maths',
            image=make_image('maths.png'),
            condition=Donation.Condition.GOOD,
            quantity=2,
            city='Solapur',
            status=Donation.Status.APPROVED,
        )

        self.client.force_login(self.requester)
        post_resp = self.client.post(
            reverse('requests_app:create'),
            {
                'requested_item': 'School books for Class 10',
                'category': self.books_cat.id,
                'quantity_required': 1,
                'city': 'Solapur',
                'reason': 'I am a student preparing for Class 10 board exams.',
                'additional_info': '',
            },
        )
        req = ItemRequest.objects.get(requester=self.requester)
        # Redirects to matches page when potential matches exist
        self.assertRedirects(post_resp, reverse('requests_app:matches', args=[req.pk]))

        # DonationMatch saved for admin review without auto-allocating the donation
        match = DonationMatch.objects.get(item_request=req, donation=donation)
        self.assertEqual(match.status, DonationMatch.Status.SUGGESTED)
        donation.refresh_from_db()
        self.assertEqual(donation.status, Donation.Status.APPROVED)

        # Dashboard shows AI-suggested matching donations and hides donor private details
        dash_resp = self.client.get(reverse('accounts:dashboard'))
        self.assertContains(dash_resp, 'AI-Suggested Matching Donations')
        self.assertContains(dash_resp, 'Class 10 Mathematics Textbooks')
        self.assertNotContains(dash_resp, '+919988776655')
        self.assertNotContains(dash_resp, '99 Secret Lane')

        # Another user cannot access requester's private match view
        self.client.force_login(self.donor)
        self.assertEqual(self.client.get(reverse('requests_app:matches', args=[req.pk])).status_code, 404)

    def test_request_assistant_fallback(self):
        self.client.force_login(self.requester)
        resp = self.client.post(
            reverse('ai_services:request_assistant'),
            data=json.dumps({'text': 'I am a student and need 2 second-hand textbooks for my studies.'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['category_slug'], 'books-education')
        self.assertEqual(data['quantity_required'], 2)
        self.assertIn('never determines eligibility', data['note'].lower())

    def test_sharecare_assistant_chat(self):
        resp = self.client.post(
            reverse('ai_services:chat'),
            data=json.dumps({'message': 'What donation categories are accepted?'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])
        self.assertIn('Books & Education', data['reply'])
        self.assertIn('cannot confirm live item stock', data['disclaimer'].lower())

    def test_foundation_admin_dashboard_stats_and_access(self):
        # Non-staff user redirected to admin login
        self.client.force_login(self.requester)
        resp_denied = self.client.get(reverse('foundation_admin_dashboard'))
        self.assertEqual(resp_denied.status_code, 302)

        Donation.objects.create(
            donor=self.donor,
            title='Pending Item',
            category=self.books_cat,
            description='A clean pending notebook set.',
            image=make_image('p.png'),
            condition=Donation.Condition.NEW,
            quantity=1,
            city='Solapur',
            status=Donation.Status.PENDING,
        )
        Donation.objects.create(
            donor=self.donor,
            title='Approved Item',
            category=self.clothes_cat,
            description='Clean approved sweater.',
            image=make_image('a.png'),
            condition=Donation.Condition.GOOD,
            quantity=1,
            city='Solapur',
            status=Donation.Status.APPROVED,
        )

        self.client.force_login(self.staff)
        resp = self.client.get(reverse('foundation_admin_dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['stats']['total_donations'], 2)
        self.assertEqual(resp.context['stats']['pending_donations'], 1)
        self.assertEqual(resp.context['stats']['approved_donations'], 1)

        refresh_resp = self.client.post(reverse('foundation_refresh_matches'))
        self.assertRedirects(refresh_resp, reverse('foundation_admin_dashboard'))

    @override_settings(AI_RATE_LIMIT_MAX_REQUESTS=2, AI_RATE_LIMIT_WINDOW_SECONDS=60)
    def test_ai_rate_limiting(self):
        self.client.force_login(self.requester)
        url = reverse('ai_services:request_assistant')
        body = json.dumps({'text': 'Need warm winter clothes for children.'})

        self.assertEqual(self.client.post(url, data=body, content_type='application/json').status_code, 200)
        self.assertEqual(self.client.post(url, data=body, content_type='application/json').status_code, 200)
        resp_limited = self.client.post(url, data=body, content_type='application/json')
        self.assertEqual(resp_limited.status_code, 429)
        self.assertTrue(resp_limited.json()['rate_limited'])
