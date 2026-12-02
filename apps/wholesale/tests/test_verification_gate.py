import json

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.tests.helpers import force_admin_login, force_customer_login
from apps.wholesale.models import WholesaleAccount

User = get_user_model()


class WholesaleVerificationGateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_superuser(username='wholesale-owner', password='test-password')
        cls.staff = User.objects.create_user(username='wholesale-staff', is_staff=True)
        cls.user = User.objects.create_user(username='pending-trade', first_name='Ananya', phone_number='+919876543210', phone_verified=True)
        cls.account = WholesaleAccount.objects.create(user=cls.user)

    def setUp(self):
        force_customer_login(self.client, self.user, mode='wholesale')
        self.admin = Client()
        force_admin_login(self.admin, self.owner)
        self.list_url = reverse('dashboard:wholesale')
        self.verify_url = reverse('dashboard:wholesale_verify', args=[self.account.pk])

    def approval_data(self):
        response = self.admin.get(self.list_url, {'status': 'all'})
        account = next(a for a in response.context['rows'] if a.pk == self.account.pk)
        return {'phone_number': account.user.phone_number, 'version': account.verification_version}

    def test_pending_documents_redirect_to_instructions_without_catalogue_or_navigation(self):
        for path in ['/', '/shop', '/product/anything', '/cart', '/account', '/wholesale/catalogue', '/wholesale/profile', '/wholesale/cart', '/wholesale/checkout', '/wholesale/orders/example', '/unknown-route']:
            response = self.client.get(path)
            self.assertRedirects(response, '/wholesale/dashboard', fetch_redirect_response=False)
            self.assertIn('no-store', response['Cache-Control'])
        response = self.client.get('/wholesale/dashboard')
        self.assertContains(response, '7001613061')
        self.assertContains(response, self.user.phone_number)
        self.assertContains(response, 'tel:+917001613061')
        self.assertNotContains(response, 'Primary navigation')
        self.assertNotContains(response, 'Shop eyewear')
        self.assertNotContains(response, 'Complete business profile')
        self.assertNotContains(response, self.account.reference_id)
        self.assertTrue(response.context['initial']['wholesaleVerificationPending'])

    def test_pending_api_access_is_denied_including_profile_locations_and_unknown_endpoints(self):
        for path in ['/backend/wholesale/catalogue/lenses/', '/backend/wholesale/dashboard/', '/backend/wholesale/cart/', '/backend/wholesale/profile/', '/backend/api/wholesale/orders/', '/backend/locations/addresses/', '/backend/unknown/']:
            for method in ['get', 'post']:
                response = getattr(self.client, method)(path)
                self.assertEqual(response.status_code, 403, (method, path))
                self.assertEqual(response.json()['error']['code'], 'wholesale_verification_required')
                self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(self.client.get('/backend/catalogue/products/').status_code, 403)
        status = self.client.get('/backend/wholesale/status/')
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json()['verification']['phone_number'], '+917001613061')
        self.assertIn('no-store', status['Cache-Control'])
        self.assertFalse(self.client.get('/backend/auth/session/').json()['wholesale']['is_approved'])
        self.assertEqual(self.client.get('/backend/auth/csrf/').status_code, 200)

    def test_owner_approval_unlocks_the_same_customer_session_and_creates_an_audit(self):
        response = self.admin.post(self.verify_url, self.approval_data())
        self.assertRedirects(response, self.list_url)
        self.account.refresh_from_db()
        self.assertTrue(self.account.is_approved)
        self.assertEqual(self.account.approved_by, self.owner)
        self.assertIsNotNone(self.account.approved_at)
        self.assertTrue(self.client.get('/backend/auth/session/').json()['wholesale']['is_approved'])
        self.assertEqual(self.client.get('/backend/wholesale/dashboard/').status_code, 200)
        self.assertEqual(self.client.get('/wholesale/catalogue').status_code, 200)
        log = LogEntry.objects.get(object_id=str(self.account.pk))
        changes = json.loads(log.change_message)
        self.assertEqual(changes['before']['status'], 'unverified')
        self.assertEqual(changes['after']['status'], 'approved')
        self.assertEqual(changes['after']['phone_number'], self.user.phone_number)
        self.assertEqual(log.user_id, self.owner.pk)

    def test_admin_permissions_and_post_only_action(self):
        for user in [None, self.user, self.staff]:
            client = Client()
            if user:
                force_admin_login(client, user)
            expected = 403 if user else 302
            self.assertEqual(client.get(self.list_url).status_code, expected)
            self.assertEqual(client.post(self.verify_url, {}).status_code, expected)
        self.assertEqual(self.admin.get(self.verify_url).status_code, 405)
        self.account.refresh_from_db()
        self.assertFalse(self.account.is_approved)

    def test_stale_phone_number_cannot_be_approved(self):
        data = self.approval_data()
        User.objects.filter(pk=self.user.pk).update(phone_number='+919876543219')
        self.assertEqual(self.admin.post(self.verify_url, data).status_code, 409)
        self.account.refresh_from_db()
        self.assertFalse(self.account.is_approved)
        self.assertFalse(LogEntry.objects.exists())

    def test_forged_confirmation_number_or_token_cannot_approve(self):
        data = self.approval_data()
        self.assertEqual(self.admin.post(self.verify_url, {**data, 'phone_number': '+919876543219'}).status_code, 409)
        self.assertEqual(self.admin.post(self.verify_url, {**data, 'version': 'forged'}).status_code, 409)
        self.account.refresh_from_db()
        self.assertFalse(self.account.is_approved)

    def test_csrf_is_required_for_approval(self):
        client = Client(enforce_csrf_checks=True)
        force_admin_login(client, self.owner)
        self.assertEqual(client.post(self.verify_url, self.approval_data()).status_code, 403)
        self.account.refresh_from_db()
        self.assertFalse(self.account.is_approved)

    def test_inactive_or_unverified_login_number_cannot_be_approved(self):
        for changes in [{'is_active': False}, {'is_active': True, 'phone_verified': False}]:
            User.objects.filter(pk=self.user.pk).update(**changes)
            self.admin.post(self.verify_url, self.approval_data())
            self.account.refresh_from_db()
            self.assertFalse(self.account.is_approved)
        self.assertFalse(LogEntry.objects.exists())

    def test_repeated_approval_cannot_change_the_original_approval_record(self):
        data = self.approval_data()
        self.admin.post(self.verify_url, data)
        self.account.refresh_from_db()
        approved_at = self.account.approved_at
        self.assertEqual(self.admin.post(self.verify_url, data).status_code, 409)
        self.admin.post(self.verify_url, self.approval_data())
        self.account.refresh_from_db()
        self.assertEqual(self.account.approved_at, approved_at)
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_search_and_status_filters(self):
        response = self.admin.get(self.list_url, {'q': '98765 43210'})
        self.assertContains(response, self.user.phone_number)
        self.assertContains(self.admin.get(self.list_url, {'q': 'Ananya'}), self.user.phone_number)
        self.assertNotContains(self.admin.get(self.list_url, {'q': 'NoMatch'}), self.user.phone_number)
        self.admin.post(self.verify_url, self.approval_data())
        self.assertEqual(list(self.admin.get(self.list_url).context['rows']), [])
        self.assertContains(self.admin.get(self.list_url, {'status': 'approved'}), self.user.phone_number)

    def test_suspended_account_loses_access_on_the_next_request(self):
        self.admin.post(self.verify_url, self.approval_data())
        self.assertEqual(self.client.get('/backend/wholesale/dashboard/').status_code, 200)
        WholesaleAccount.objects.filter(pk=self.account.pk).update(status='suspended')
        self.assertEqual(self.client.get('/backend/wholesale/dashboard/').status_code, 403)
        self.assertFalse(self.client.get('/backend/auth/session/').json()['wholesale']['is_approved'])
        self.assertRedirects(self.client.get('/wholesale/catalogue'), '/wholesale/dashboard', fetch_redirect_response=False)

    def test_pending_customer_can_sign_out_and_guests_can_still_browse(self):
        self.assertEqual(self.client.post('/backend/auth/logout/').status_code, 200)
        self.assertFalse(self.client.get('/backend/auth/session/').json()['authenticated'])
        self.assertEqual(self.client.get('/shop').status_code, 200)
        self.assertEqual(Client().get('/shop').status_code, 200)

    def test_unverification_revokes_access_for_the_current_session_and_preserves_account(self):
        self.admin.post(self.verify_url, self.approval_data())
        self.account.refresh_from_db()
        approved_at = self.account.approved_at
        account_id = self.account.pk
        user_id = self.user.pk
        unverify_url = reverse('dashboard:wholesale_unverify', args=[account_id])
        approved_page = self.admin.get(self.list_url, {'status': 'approved'})
        self.assertContains(approved_page, 'Unverify wholesale account')
        response = self.admin.post(unverify_url, self.approval_data())
        self.assertRedirects(response, self.list_url)
        self.account.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(self.account.status, 'unverified')
        self.assertIsNone(self.account.approved_by)
        self.assertIsNone(self.account.approved_at)
        self.assertEqual(self.account.pk, account_id)
        self.assertEqual(self.account.user_id, user_id)
        self.assertTrue(self.user.phone_verified)
        session = self.client.get('/backend/auth/session/').json()
        self.assertTrue(session['authenticated'])
        self.assertFalse(session['wholesale']['is_approved'])
        for path in ['/backend/wholesale/catalogue/lenses/', '/backend/wholesale/cart/', '/backend/wholesale/profile/', '/backend/api/wholesale/orders/']:
            self.assertEqual(self.client.get(path).status_code, 403, path)
        self.assertRedirects(self.client.get('/wholesale/catalogue'), '/wholesale/dashboard', fetch_redirect_response=False)
        log = LogEntry.objects.latest('pk')
        changes = json.loads(log.change_message)
        self.assertEqual(changes['summary'], 'Removed wholesale verification and access')
        self.assertEqual(changes['before']['approved_by'], self.owner.pk)
        self.assertTrue(changes['before']['approved_at'].startswith(approved_at.strftime('%Y-%m-%dT%H:%M:%S')))
        self.assertEqual(changes['before']['status'], 'approved')
        self.assertEqual(changes['after']['status'], 'unverified')
        self.assertEqual(changes['after']['phone_number'], self.user.phone_number)
        self.assertEqual(log.user_id, self.owner.pk)
        self.admin.post(self.verify_url, self.approval_data())
        self.assertTrue(self.client.get('/backend/auth/session/').json()['wholesale']['is_approved'])
        self.assertEqual(self.client.get('/backend/wholesale/dashboard/').status_code, 200)

    def test_unverification_requires_owner_post_csrf_and_current_phone_confirmation(self):
        self.admin.post(self.verify_url, self.approval_data())
        url = reverse('dashboard:wholesale_unverify', args=[self.account.pk])
        data = self.approval_data()
        for user in [None, self.user, self.staff]:
            client = Client()
            if user:
                force_admin_login(client, user)
            self.assertEqual(client.post(url, data).status_code, 403 if user else 302)
        self.assertEqual(self.admin.get(url).status_code, 405)
        protected = Client(enforce_csrf_checks=True)
        force_admin_login(protected, self.owner)
        self.assertEqual(protected.post(url, data).status_code, 403)
        self.assertEqual(self.admin.post(url, {**data, 'phone_number': '+919876543219'}).status_code, 409)
        self.assertEqual(self.admin.post(url, {**data, 'version': 'forged'}).status_code, 409)
        self.account.refresh_from_db()
        self.assertTrue(self.account.is_approved)
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_stale_unverification_cannot_revoke_a_newer_approval(self):
        self.admin.post(self.verify_url, self.approval_data())
        url = reverse('dashboard:wholesale_unverify', args=[self.account.pk])
        old_confirmation = self.approval_data()
        self.admin.post(url, old_confirmation)
        self.admin.post(self.verify_url, self.approval_data())
        self.assertEqual(self.admin.post(url, old_confirmation).status_code, 409)
        self.account.refresh_from_db()
        self.assertTrue(self.account.is_approved)
        self.assertEqual(LogEntry.objects.count(), 3)

    def test_repeated_unverification_does_not_add_another_audit_or_change_other_statuses(self):
        self.admin.post(self.verify_url, self.approval_data())
        url = reverse('dashboard:wholesale_unverify', args=[self.account.pk])
        data = self.approval_data()
        self.admin.post(url, data)
        self.assertEqual(self.admin.post(url, data).status_code, 409)
        self.admin.post(url, self.approval_data())
        self.assertEqual(LogEntry.objects.count(), 2)
        WholesaleAccount.objects.filter(pk=self.account.pk).update(status='suspended')
        self.admin.post(url, self.approval_data())
        self.account.refresh_from_db()
        self.assertEqual(self.account.status, 'suspended')
        self.assertEqual(LogEntry.objects.count(), 2)
