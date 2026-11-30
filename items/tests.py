import json
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, Client, override_settings
from django.core import mail
from django.core.cache import cache
from django.contrib.auth.models import User
from django.utils import timezone
from django.urls import reverse

from .models import (
    ItemCategory, Location, Item, PrivateDetail,
    MatchSuggestion, Claim, VerificationChallenge, Handover
)
from .matching import find_and_save_matches_for_item, calculate_match_score


class LostAndFoundSecurityAndCoreTests(TestCase):
    def setUp(self):
        self.client = Client()

        # Users (2 Roles: Student & HeadOffice Admin)
        self.student = User.objects.create_user(
            username='student1', password='password123', email='student1@campus.edu'
        )
        self.security_user = User.objects.create_user(
            username='headoffice_admin', password='password123', email='admin@campus.edu', is_staff=True
        )

        # Category & Location
        self.category = ItemCategory.objects.create(
            name='Electronics', description='Gadgets', retention_days=30
        )
        self.location = Location.objects.create(
            name='Library 2nd Floor', campus_zone='Academic Block'
        )

        # Secret values that MUST NEVER LEAK
        self.secret_identifying_string = "CONFIDENTIAL_SERIAL_XYZ_987654"
        self.expected_answer_string = "SECRET_ANSWER_RED_STICKER"

        # Found Item with Private Details
        self.found_item = Item.objects.create(
            title='MacBook Pro 14 Space Gray',
            description='Found on reading desk 4',
            item_type='FOUND',
            category=self.category,
            location=self.location,
            event_date=timezone.now().date(),
            reporter_name='Officer Desk',
            reporter_contact='sec@campus.edu',
            status='REPORTED'
        )

        self.private_detail = PrivateDetail.objects.create(
            item=self.found_item,
            secret_detail=self.secret_identifying_string,
            verification_question="What unique sticker is on the bottom shell?",
            expected_answer=self.expected_answer_string
        )

    def test_private_detail_never_leaks_on_public_board_across_all_states(self):
        """
        SECURITY AUDIT REQUIREMENT:
        Assert exhaustively that secret identifying details and answers
        NEVER appear in any public board response (HTML or JSON) for every item state.
        """
        states_to_test = ['REPORTED', 'MATCH_SUGGESTED', 'CLAIM_PENDING', 'HANDED_OVER']

        for state in states_to_test:
            self.found_item.status = state
            self.found_item.save(update_fields=['status'])

            # 1. Test HTML Board
            response_html = self.client.get(reverse('board'))
            self.assertEqual(response_html.status_code, 200)
            content_html = response_html.content.decode('utf-8')
            self.assertNotIn(self.secret_identifying_string, content_html, f"Leaked in HTML board during state {state}")
            self.assertNotIn(self.expected_answer_string, content_html, f"Answer leaked in HTML board during state {state}")

            # 2. Test JSON API Board
            response_api = self.client.get(reverse('api_board'))
            self.assertEqual(response_api.status_code, 200)
            content_api = response_api.content.decode('utf-8')
            self.assertNotIn(self.secret_identifying_string, content_api, f"Leaked in JSON API during state {state}")
            self.assertNotIn(self.expected_answer_string, content_api, f"Answer leaked in JSON API during state {state}")

    def test_private_detail_never_leaks_on_public_item_detail(self):
        """
        Public item detail view can show the question, but MUST NEVER show
        the secret detail string or the expected answer string.
        """
        response = self.client.get(reverse('item_detail', args=[self.found_item.id]))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        # The question is safe to display to help claimant prepare
        self.assertIn("What unique sticker is on the bottom shell?", content)

        # The secret markings and expected answer must NOT appear
        self.assertNotIn(self.secret_identifying_string, content)
        self.assertNotIn(self.expected_answer_string, content)

    def test_matching_engine_accuracy(self):
        """
        Tests that when a Lost item is reported matching category, keywords,
        location, and date, it scores >= 70% and generates a MatchSuggestion.
        """
        lost_item = Item.objects.create(
            title='MacBook Pro 14',
            description='Lost my space gray MacBook Pro laptop on reading desk in the library',
            item_type='LOST',
            category=self.category,
            location=self.location,
            event_date=timezone.now().date(),
            reporter_name='Student User',
            reporter_contact='student1@campus.edu',
        )

        score, reason = calculate_match_score(lost_item, self.found_item)
        self.assertGreaterEqual(score, 70, f"Expected match score >= 70%, got {score}. Reason: {reason}")

        # Trigger automatic match generator
        matches = find_and_save_matches_for_item(lost_item)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].found_item, self.found_item)
        self.assertEqual(matches[0].lost_item, lost_item)

    def test_claim_and_verification_scoring(self):
        """
        Tests that claimant answering with the expected answer passes verification,
        and an incorrect answer does not auto-pass.
        """
        # Correct answer test
        claim_correct = Claim.objects.create(
            item=self.found_item,
            claimant_name="Alice",
            claimant_contact="alice@campus.edu",
            claimant_user=self.student
        )
        is_passed = self.private_detail.verify_answer("It has a SECRET_ANSWER_RED_STICKER on the bottom corner")
        self.assertTrue(is_passed)

        # Incorrect answer test
        is_failed = self.private_detail.verify_answer("I think it is completely clean with no stickers")
        self.assertFalse(is_failed)

    def test_handover_permission_restriction(self):
        """
        Supervised handover requires security personnel role.
        Unauthenticated or regular student cannot execute handover.
        """
        claim = Claim.objects.create(
            item=self.found_item,
            claimant_name="Alice",
            claimant_contact="alice@campus.edu",
            status='VERIFIED'
        )

        # 1. Unauthenticated user cannot access handover page (redirects to login)
        response_anon = self.client.get(reverse('execute_handover', args=[claim.id]))
        self.assertEqual(response_anon.status_code, 302)

        # 2. Regular student cannot access handover page
        self.client.force_login(self.student)
        response_student = self.client.get(reverse('execute_handover', args=[claim.id]))
        self.assertEqual(response_student.status_code, 302)  # user_passes_test redirects

        # 3. Security officer CAN access handover page
        self.client.force_login(self.security_user)
        response_security = self.client.get(reverse('execute_handover', args=[claim.id]))
        self.assertEqual(response_security.status_code, 200)

    def test_ageing_unclaimed_disposal_flag(self):
        """
        Items older than retention_days (30 days) are flagged as aged unclaimed.
        """
        self.assertFalse(self.found_item.is_aged_unclaimed)

        # Age the event date past 30 days
        self.found_item.event_date = timezone.now().date() - timedelta(days=35)
        self.found_item.save(update_fields=['event_date'])

        self.assertTrue(self.found_item.is_aged_unclaimed)

    def test_admin_crud_permissions_and_actions(self):
        """
        Verify that Admin CRUD operations require staff permissions
        and correctly allow managing categories, locations, and items.
        """
        # Anonymous and student cannot access admin dashboard
        response_anon = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response_anon.status_code, 302)

        self.client.force_login(self.student)
        response_student = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response_student.status_code, 302)

        # Staff admin user can access
        self.client.force_login(self.security_user)
        response_admin = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response_admin.status_code, 200)
        self.assertContains(response_admin, "Admin Dashboard")

        # Admin can view category list and create category
        resp_cat_list = self.client.get(reverse('admin_category_list'))
        self.assertEqual(resp_cat_list.status_code, 200)

        resp_cat_create = self.client.post(reverse('admin_category_create'), {
            'name': 'Test New Category',
            'description': 'Test Category Description',
            'retention_days': 45
        })
        self.assertEqual(resp_cat_create.status_code, 302)
        self.assertTrue(ItemCategory.objects.filter(name='Test New Category').exists())

        # Admin can view location list and create location
        resp_loc_create = self.client.post(reverse('admin_location_create'), {
            'name': 'Block 55 Seminar Hall',
            'campus_zone': 'Academic Block'
        })
        self.assertEqual(resp_loc_create.status_code, 302)
        self.assertTrue(Location.objects.filter(name='Block 55 Seminar Hall').exists())

        # Admin can view item list and edit item
        resp_item_list = self.client.get(reverse('admin_item_list'))
        self.assertEqual(resp_item_list.status_code, 200)

        # Student (even if reporter of item) MUST NOT be able to access Admin CRUD edit/delete
        student_item = Item.objects.create(
            title='Student Own Item',
            item_type='LOST',
            category=self.category,
            location=self.location,
            reporter_user=self.student,
            reporter_name='Student',
            reporter_contact='student1@campus.edu',
        )
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('admin_item_edit', args=[student_item.id])).status_code, 302)
        self.assertEqual(self.client.get(reverse('admin_item_delete', args=[student_item.id])).status_code, 302)
        self.assertEqual(self.client.get(reverse('admin_category_list')).status_code, 302)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_claim_sends_email_to_finder(self):
        """
        When a claimant submits a claim on a FOUND item, an email notification
        must be sent via django.core.mail to the finder who reported the item.
        """
        mail.outbox = []
        resp = self.client.post(reverse('claim_item', args=[self.found_item.id]), {
            'claimant_name': 'Rahul Verma',
            'claimant_contact': 'rahul@lpu.in',
            'challenge_response': 'Gryffindor sticker',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['sec@campus.edu'])
        self.assertIn(self.found_item.title, mail.outbox[0].subject)
        self.assertIn('Rahul Verma', mail.outbox[0].body)

    @patch('items.views.verify_firebase_id_token')
    def test_firebase_oauth_login_creates_and_logs_in_user(self, mock_verify):
        """
        Verify Firebase OAuth endpoint verifies token, creates user if new,
        and logs them into Django session.
        """
        mock_verify.return_value = {
            'uid': 'firebase_uid_999',
            'email': 'firebase_student@lpu.in',
            'name': 'Firebase Student',
        }
        resp = self.client.post(
            reverse('firebase_login'),
            data=json.dumps({'id_token': 'fake-firebase-jwt'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json().get('success'))
        user = User.objects.get(email='firebase_student@lpu.in')
        self.assertEqual(int(self.client.session['_auth_user_id']), user.id)

    @override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
    def test_board_cache_populated_and_invalidated(self):
        """
        Verify board_view caches default board data and invalidation clears it.
        """
        from items.views import invalidate_board_cache
        cache.clear()
        resp = self.client.get(reverse('board'))
        self.assertEqual(resp.status_code, 200)
        self.assertIsNotNone(cache.get('board_items_default'))

        invalidate_board_cache()
        self.assertIsNone(cache.get('board_items_default'))

    def test_report_item_photo_upload_files_and_base64(self):
        """
        Verify user-uploaded photo (both multipart FILES and base64 fallback)
        is saved and rendered on the board and my-items dashboard.
        """
        import base64
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_login(self.student)

        # 1. Multipart file upload
        buf = io.BytesIO()
        Image.new('RGB', (120, 120), color='blue').save(buf, format='JPEG')
        buf.seek(0)
        uploaded = SimpleUploadedFile('student_bag.jpg', buf.read(), content_type='image/jpeg')

        resp1 = self.client.post(reverse('report_item'), {
            'item_type': 'FOUND',
            'title': 'Uploaded Multipart Bag',
            'category': self.category.id,
            'location': self.location.id,
            'event_date': timezone.now().date().isoformat(),
            'description': 'Found near Block 34',
            'reporter_name': 'Student One',
            'reporter_contact': 'student1@campus.edu',
            'photo': uploaded,
        })
        self.assertEqual(resp1.status_code, 302)
        item1 = Item.objects.get(title='Uploaded Multipart Bag')
        self.assertTrue(bool(item1.photo))

        # 2. Base64 fallback upload (for clipboard paste / drag-and-drop)
        buf2 = io.BytesIO()
        Image.new('RGB', (120, 120), color='green').save(buf2, format='PNG')
        b64_str = 'data:image/png;base64,' + base64.b64encode(buf2.getvalue()).decode('utf-8')

        resp2 = self.client.post(reverse('report_item'), {
            'item_type': 'LOST',
            'title': 'Uploaded Base64 Wallet',
            'category': self.category.id,
            'location': self.location.id,
            'event_date': timezone.now().date().isoformat(),
            'description': 'Lost near Library',
            'reporter_name': 'Student One',
            'reporter_contact': 'student1@campus.edu',
            'photo_base64': b64_str,
        })
        self.assertEqual(resp2.status_code, 302)
        item2 = Item.objects.get(title='Uploaded Base64 Wallet')
        self.assertTrue(bool(item2.photo))

        # Verify both photos render on public board and my-items dashboard
        board_html = self.client.get(reverse('board')).content.decode('utf-8')
        my_items_html = self.client.get(reverse('my_items')).content.decode('utf-8')
        self.assertIn(item1.photo.url, board_html)
        self.assertIn(item2.photo.url, board_html)
        self.assertIn(item1.photo.url, my_items_html)
        self.assertIn(item2.photo.url, my_items_html)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_forgot_password_flow_sends_reset_email(self):
        """
        Verify Forgot Password page loads and sends a password reset link via django.core.mail.
        """
        mail.outbox = []
        resp_get = self.client.get(reverse('password_reset'))
        self.assertEqual(resp_get.status_code, 200)

        resp_post = self.client.post(reverse('password_reset'), {'email': 'student1@campus.edu'})
        self.assertEqual(resp_post.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['student1@campus.edu'])
        self.assertIn('/reset/', mail.outbox[0].body)

    def test_login_with_username_and_email(self):
        """
        Verify users can log in using either their username or their email address.
        """
        # 1. Login with email
        resp_email = self.client.post(reverse('login'), {
            'username': 'student1@campus.edu',
            'password': 'password123',
        })
        self.assertEqual(resp_email.status_code, 302)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.student.id)

        self.client.logout()

        # 2. Login with username
        resp_user = self.client.post(reverse('login'), {
            'username': 'student1',
            'password': 'password123',
        })
        self.assertEqual(resp_user.status_code, 302)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.student.id)

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        ADMIN_APPROVAL_EMAIL='ankitmina2512@gmail.com',
    )
    def test_admin_registration_requires_valid_otp_sent_to_owner(self):
        """
        Verify HeadOffice (Admin) registration sends OTP to ankitmina2512@gmail.com
        and ONLY creates the admin account when the exact OTP is submitted.
        """
        mail.outbox = []
        resp = self.client.post(reverse('admin_register'), {
            'username': 'new_headoffice_admin',
            'email': 'applicant@lpu.in',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['ankitmina2512@gmail.com'])
        # User must NOT exist before OTP verification
        self.assertFalse(User.objects.filter(username='new_headoffice_admin').exists())

        otp = self.client.session['pending_admin_reg']['otp']

        # Wrong OTP must NOT create admin
        resp_wrong = self.client.post(reverse('admin_register_verify'), {'otp': '000000'})
        self.assertEqual(resp_wrong.status_code, 200)
        self.assertFalse(User.objects.filter(username='new_headoffice_admin').exists())

        # Correct OTP creates admin with is_staff=True, is_superuser=True
        resp_ok = self.client.post(reverse('admin_register_verify'), {'otp': otp})
        self.assertEqual(resp_ok.status_code, 302)
        created = User.objects.get(username='new_headoffice_admin')
        self.assertTrue(created.is_staff)
        self.assertTrue(created.is_superuser)

    def test_admin_login_rejects_student_account(self):
        """
        Verify selecting HeadOffice (Admin) role on /login/ rejects Student credentials
        with an error and does not log them in.
        """
        resp = self.client.post(reverse('login'), {
            'username': self.student.email,
            'password': 'password123',
            'login_role': 'admin',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.wsgi_request.user.is_authenticated)
        self.assertContains(resp, 'Student account, not a HeadOffice (Admin) account')

        # Admin credentials with login_role='admin' succeed
        resp_admin = self.client.post(reverse('login'), {
            'username': self.security_user.username,
            'password': 'password123',
            'login_role': 'admin',
        })
        self.assertEqual(resp_admin.status_code, 302)
        self.assertTrue(resp_admin.wsgi_request.user.is_authenticated)

    def test_duplicate_email_rejected_in_admin_and_student_registration(self):
        """
        Verify an email already registered for a Student account cannot be reused
        to register an Admin (or another Student) account.
        """
        mail.outbox = []
        resp_admin = self.client.post(reverse('admin_register'), {
            'username': 'brand_new_admin_user',
            'email': self.student.email,  # already used by self.student
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })
        self.assertEqual(resp_admin.status_code, 200)
        self.assertContains(resp_admin, 'An account with this email already exists')
        self.assertEqual(len(mail.outbox), 0)

        resp_student = self.client.post(reverse('register'), {
            'username': 'brand_new_student_user',
            'email': self.student.email.upper(),  # case-insensitive check
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })
        self.assertEqual(resp_student.status_code, 200)
        self.assertContains(resp_student, 'An account with this email already exists')
        self.assertFalse(User.objects.filter(username='brand_new_student_user').exists())

    def test_student_can_delete_own_account(self):
        """
        Verify a logged-in student can delete their own account after confirmation,
        while an admin account cannot be self-deleted via this endpoint.
        """
        temp_student = User.objects.create_user(
            username='delete_me_student', password='password123', email='deleteme@campus.edu'
        )
        self.client.force_login(temp_student)

        # GET confirmation page
        resp_get = self.client.get(reverse('delete_account'))
        self.assertEqual(resp_get.status_code, 200)

        # POST deletes user and logs out
        resp_post = self.client.post(reverse('delete_account'))
        self.assertEqual(resp_post.status_code, 302)
        self.assertFalse(User.objects.filter(username='delete_me_student').exists())

        # Admin is blocked from self-deleting here
        self.client.force_login(self.security_user)
        resp_admin = self.client.post(reverse('delete_account'))
        self.assertEqual(resp_admin.status_code, 302)
        self.assertTrue(User.objects.filter(pk=self.security_user.pk).exists())

    @patch('items.views.verify_firebase_id_token')
    def test_firebase_google_login_rejects_admin_email(self, mock_verify):
        """
        Verify Google OAuth login rejects an email belonging to a HeadOffice (Admin) account
        and returns an error instead of logging in.
        """
        mock_verify.return_value = {
            'uid': 'admin-uid-999',
            'email': self.security_user.email,
            'name': 'HeadOffice Admin',
        }
        resp = self.client.post(
            reverse('firebase_login'),
            data=json.dumps({'id_token': 'fake-admin-token'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 403)
        data = resp.json()
        self.assertFalse(data['success'])
        self.assertIn('HeadOffice (Admin)', data['error'])
        self.assertFalse(resp.wsgi_request.user.is_authenticated)

