from datetime import timedelta
from django.test import TestCase, Client
from django.contrib.auth.models import User, Group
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

        # Users & Security Group
        self.security_group = Group.objects.create(name='Security')
        
        self.student = User.objects.create_user(
            username='student1', password='password123', email='student1@campus.edu'
        )
        self.security_user = User.objects.create_user(
            username='security1', password='password123', email='guard1@campus.edu', is_staff=True
        )
        self.security_user.groups.add(self.security_group)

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
