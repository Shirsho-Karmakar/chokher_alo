import hashlib
import json
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import PhoneEmailVerificationReceipt
from apps.accounts.phone_email import (
    InvalidPhoneEmailVerification, PhoneEmailUnavailable,
    verified_phone_number, verified_identity, PhoneEmailIdentity,
)
from apps.wholesale.models import WholesaleAccount


RESULT_URL = "https://user.phone.email/user_randomVerification123.json"
IDENTITY = {"user_country_code": "+91", "user_phone_number": "9876543210"}


@override_settings(PHONE_EMAIL_CLIENT_ID="11801880840478663699")
class PhoneEmailProviderTests(SimpleTestCase):
    def test_rejects_untrusted_urls_before_network_access(self):
        urls = [None, "", "http://user.phone.email/user_x.json",
                "https://evil.example/user_x.json", "https://user.phone.email.evil.example/user_x.json",
                "https://user.phone.email@127.0.0.1/user_x.json",
                "https://user.phone.email:443/user_x.json", "https://user.phone.email/../user_x.json",
                "https://user.phone.email/user_x.json?q=1", "https://user.phone.email/user_x.json#fragment",
                "https://user.phone.email/user_%2ex.json", "https://user.phone.email/user_x.json\n",
                "https://user.phone.email/\tuser_x.json", "https://user.phone.email/" + "x" * 513]
        with patch("apps.accounts.phone_email.build_opener") as opener:
            for url in urls:
                with self.subTest(url=url), self.assertRaises(InvalidPhoneEmailVerification):
                    verified_phone_number(url)
            opener.assert_not_called()

    @patch("apps.accounts.phone_email.build_opener")
    def test_fetches_provider_result_with_a_timeout_and_size_limit(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = json.dumps(IDENTITY).encode()
        self.assertEqual(verified_phone_number(RESULT_URL), "+919876543210")
        args, kwargs = opener.return_value.open.call_args
        self.assertEqual(args[0].full_url, RESULT_URL)
        self.assertEqual(kwargs["timeout"], 10)
        response.read.assert_called_once_with(16385)
        handler = opener.call_args.args[0]
        self.assertIsNone(handler.redirect_request(None, None, 302, "", {}, "http://127.0.0.1"))

    @patch("apps.accounts.phone_email.build_opener")
    def test_reads_and_normalizes_names_from_provider_identity(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            **IDENTITY, "user_first_name": "  Ananya  ", "user_last_name": " Roy   Chowdhury ",
        }).encode()
        identity = verified_identity(RESULT_URL)
        self.assertEqual(identity, PhoneEmailIdentity("+919876543210", "Ananya", "Roy Chowdhury"))
        self.assertEqual(identity.full_name, "Ananya Roy Chowdhury")

    @patch("apps.accounts.phone_email.build_opener")
    def test_optional_or_invalid_provider_names(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.status = 200
        for names in ({}, {"user_first_name": None, "user_last_name": ""}):
            response.read.return_value = json.dumps({**IDENTITY, **names}).encode()
            self.assertEqual(verified_identity(RESULT_URL).full_name, "")
        for name in (["Ananya"], {"name": "Ananya"}, 42, False, "A" * 151, "Ananya\x00Roy"):
            response.read.return_value = json.dumps({**IDENTITY, "user_first_name": name}).encode()
            with self.subTest(name=name), self.assertRaises(InvalidPhoneEmailVerification):
                verified_identity(RESULT_URL)

    @patch("apps.accounts.phone_email.build_opener")
    def test_rejects_invalid_identities_and_malformed_payloads(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.status = 200
        payloads = [b"not json", b"[]", b"null", b"{}", b"x" * 16385,
                    json.dumps({**IDENTITY, "user_country_code": "+1"}).encode(),
                    json.dumps({**IDENTITY, "user_phone_number": "123"}).encode(),
                    json.dumps({**IDENTITY, "user_phone_number": 9876543210}).encode(),
                    json.dumps({**IDENTITY, "client_id": "another-account"}).encode()]
        for raw in payloads:
            response.read.return_value = raw
            with self.subTest(raw=raw[:100]), self.assertRaises(InvalidPhoneEmailVerification):
                verified_phone_number(RESULT_URL)

    @patch("apps.accounts.phone_email.build_opener")
    def test_provider_errors_are_classified_without_exposing_the_url(self, opener):
        for status, expected in [(301, InvalidPhoneEmailVerification), (404, InvalidPhoneEmailVerification),
                                 (429, PhoneEmailUnavailable), (500, PhoneEmailUnavailable)]:
            opener.return_value.open.side_effect = HTTPError(RESULT_URL, status, "private", {}, None)
            with self.subTest(status=status), self.assertRaises(expected) as raised:
                verified_phone_number(RESULT_URL)
            self.assertEqual(str(raised.exception), "")
        for error in (URLError("private"), TimeoutError(), OSError()):
            opener.return_value.open.side_effect = error
            with self.assertRaises(PhoneEmailUnavailable):
                verified_phone_number(RESULT_URL)


@override_settings(PHONE_EMAIL_CLIENT_ID="11801880840478663699")
class PhoneEmailLoginTests(TestCase):
    def setUp(self):
        self.provider = patch("apps.accounts.views.verified_identity", return_value=PhoneEmailIdentity("+919876543210", "Ananya", "Roy Chowdhury")).start()
        self.addCleanup(patch.stopall)

    def start(self, client=None, wholesale=False, action=None):
        client = client or self.client
        response = client.post(reverse("wholesale:phone_email_start" if wholesale else "accounts:phone_email_start"), {"auth_action": action} if action else {})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def verify(self, *, client=None, wholesale=False, attempt=None, **extra):
        client = client or self.client
        attempt = attempt or self.start(client, wholesale)
        return client.post(reverse("wholesale:phone_email_verify" if wholesale else "accounts:phone_email_verify"), {
            "attempt_token": attempt["attempt_token"], "user_json_url": RESULT_URL,
            **extra,
        })

    def test_retail_creates_verified_customer_and_normalizes_name(self):
        response = self.verify(phone_number="+919999999999")
        self.assertEqual(response.status_code, 200)
        user = get_user_model().objects.get(phone_number="+919876543210")
        self.assertTrue(user.phone_verified)
        self.assertEqual(user.get_full_name(), "Ananya Roy Chowdhury")
        self.assertFalse(user.has_usable_password())
        self.assertFalse(WholesaleAccount.objects.filter(user=user).exists())
        self.assertEqual(self.client.session["account_mode"], "retail")
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))
        receipt = PhoneEmailVerificationReceipt.objects.get()
        self.assertEqual(receipt.pk, hashlib.sha256(RESULT_URL.encode()).hexdigest())
        self.assertNotIn(RESULT_URL, str(dict(self.client.session)))

    @patch("apps.accounts.phone_email.build_opener")
    def test_signup_saves_name_from_the_fetched_provider_response(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            **IDENTITY, "user_first_name": "  অনন্যা ", "user_last_name": " রায়  চৌধুরী ",
        }).encode()
        with patch("apps.accounts.views.verified_identity", wraps=verified_identity):
            result = self.verify(attempt=self.start(action="signup"), full_name="Browser replacement")
        self.assertEqual(result.status_code, 200)
        user = get_user_model().objects.get()
        self.assertEqual(user.get_full_name(), "অনন্যা রায় চৌধুরী")
        session = self.client.get(reverse("accounts:session")).json()
        self.assertEqual(session["user"]["first_name"], "অনন্যা")
        self.assertEqual(session["user"]["last_name"], "রায় চৌধুরী")
        opener.return_value.open.assert_called_once()

    def test_reuses_existing_user(self):
        user = get_user_model().objects.create_user(username="existing", phone_number="+919876543210")
        response = self.verify()
        self.assertFalse(response.json()["user_created"])
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))

    def test_login_uses_existing_account_without_requiring_or_changing_name(self):
        user = get_user_model().objects.create_user(username="returning", phone_number="+919876543210", first_name="Original")
        attempt = self.start(action="login")
        response = self.verify(attempt=attempt, full_name="")
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Original")
        self.assertFalse(response.json()["user_created"])

    def test_login_cannot_create_account_even_if_callback_changes_action(self):
        response = self.verify(attempt=self.start(action="login"), auth_action="signup")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "account_not_found")
        self.assertFalse(get_user_model().objects.exists())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_signup_cannot_replace_existing_account(self):
        user = get_user_model().objects.create_user(username="returning", phone_number="+919876543210", first_name="Original")
        response = self.verify(attempt=self.start(action="signup"))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "account_exists")
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Original")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_signup_uses_provider_name_even_if_callback_changes_action(self):
        response = self.verify(attempt=self.start(action="signup"), full_name="", auth_action="login")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(get_user_model().objects.get().get_full_name(), "Ananya Roy Chowdhury")
        self.provider.assert_called_once_with(RESULT_URL)

    def test_widget_label_matches_the_attempt_action(self):
        response = self.client.get(self.start(action="login")["widget_url"])
        self.assertContains(response, 'data-button-label="Log in with phone"')
        response = self.client.get(self.start(action="signup")["widget_url"])
        self.assertContains(response, 'data-button-label="Sign in with phone"')

    def test_invalid_action_is_rejected_before_starting(self):
        response = self.client.post(reverse("accounts:phone_email_start"), {"auth_action": "invalid"})
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("phone_email_attempts", self.client.session)

    def test_new_attempt_ends_old_customer_session_and_discards_remembered_cookie(self):
        user = get_user_model().objects.create_user(
            username="remembered-customer", phone_number="+919876543210", phone_verified=True,
        )
        self.client.force_login(user)
        self.client.cookies["ph_email_jwt"] = "old-remembered-identity"
        response = self.client.post(reverse("accounts:phone_email_start"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies["ph_email_jwt"]["max-age"], 0)
        self.assertFalse(self.client.get(reverse("accounts:session")).json()["authenticated"])
        self.assertNotIn("_auth_user_id", self.client.session)
        self.provider.assert_not_called()
        # The old phone_verified flag cannot create a new session on its own.
        self.provider.side_effect = InvalidPhoneEmailVerification
        self.assertEqual(self.verify(attempt=response.json()).status_code, 400)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_discards_remembered_phone_email_identity(self):
        self.assertEqual(self.verify().status_code, 200)
        self.client.cookies["ph_email_jwt"] = "old-remembered-identity"
        response = self.client.post(reverse("accounts:logout"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies["ph_email_jwt"]["max-age"], 0)
        self.assertFalse(self.client.get(reverse("accounts:session")).json()["authenticated"])

    def test_wholesale_requires_approval_and_preserves_account_name(self):
        response = self.verify(wholesale=True, full_name="")
        self.assertEqual(response.status_code, 200)
        account = WholesaleAccount.objects.get()
        self.assertFalse(account.is_approved)
        self.assertEqual(self.client.session["account_mode"], "wholesale")
        self.assertEqual(response.json()["redirect_url"], reverse("wholesale:status"))
        self.assertEqual(self.client.get("/backend/cart/").status_code, 403)

    def test_approved_wholesale_account_keeps_approval(self):
        user = get_user_model().objects.create_user(username="trade", phone_number="+919876543210", first_name="Trade")
        account = WholesaleAccount.objects.create(user=user, status=WholesaleAccount.Status.APPROVED)
        response = self.verify(wholesale=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["redirect_url"], reverse("wholesale:dashboard"))
        account.refresh_from_db()
        user.refresh_from_db()
        self.assertTrue(account.is_approved)
        self.assertEqual(user.first_name, "Trade")

    def test_staff_and_inactive_accounts_cannot_use_customer_login(self):
        user = get_user_model().objects.create_user(username="blocked", phone_number="+919876543210", is_staff=True)
        self.assertEqual(self.verify().status_code, 403)
        self.assertNotIn("_auth_user_id", self.client.session)
        user.is_staff = False
        user.is_active = False
        user.save()
        self.assertEqual(self.verify(user_json_url=RESULT_URL.replace("123", "456")).status_code, 403)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_browser_name_cannot_override_provider_profile(self):
        response = self.verify(full_name="Forged name " * 30)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(get_user_model().objects.get().get_full_name(), "Ananya Roy Chowdhury")
        self.provider.assert_called_once_with(RESULT_URL)

    def test_missing_provider_names_do_not_block_phone_verification(self):
        self.provider.return_value = PhoneEmailIdentity("+919876543210")
        response = self.verify(attempt=self.start(action="signup"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(get_user_model().objects.get().get_full_name(), "")

    def test_provider_name_fills_a_legacy_account_without_a_saved_name(self):
        user = get_user_model().objects.create_user(username="unnamed", phone_number="+919876543210")
        response = self.verify(attempt=self.start(action="login"))
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.get_full_name(), "Ananya Roy Chowdhury")

    def test_missing_provider_name_does_not_clear_an_existing_name(self):
        user = get_user_model().objects.create_user(username="named", phone_number="+919876543210", first_name="Original", last_name="Customer")
        self.provider.return_value = PhoneEmailIdentity("+919876543210")
        self.assertEqual(self.verify().status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.get_full_name(), "Original Customer")

    def test_result_cannot_be_replayed_in_another_session(self):
        self.assertEqual(self.verify().status_code, 200)
        response = self.verify(client=Client())
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "phone_email_used")
        self.provider.assert_called_once()

    def test_receipt_uniqueness_race_does_not_create_a_login(self):
        from django.db import IntegrityError
        with patch("apps.accounts.views.PhoneEmailVerificationReceipt.objects.create", side_effect=IntegrityError):
            response = self.verify()
        self.assertEqual(response.status_code, 409)
        self.assertFalse(get_user_model().objects.exists())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_attempt_is_bound_to_browser_and_portal(self):
        attempt = self.start()
        self.assertEqual(self.verify(client=Client(), attempt=attempt).status_code, 400)
        self.assertEqual(self.verify(wholesale=True, attempt=attempt).status_code, 400)
        self.assertEqual(self.verify(attempt=attempt, attempt_token="forged").status_code, 400)
        self.provider.assert_not_called()

    def test_expired_and_replaced_attempts_are_rejected(self):
        attempt = self.start()
        self.start()
        self.assertEqual(self.verify(attempt=attempt).status_code, 400)
        attempt = self.start()
        session = self.client.session
        attempts = session["phone_email_attempts"]
        attempts["retail"]["expires_at"] = 0
        session["phone_email_attempts"] = attempts
        session.save()
        self.assertEqual(self.verify(attempt=attempt).status_code, 400)
        self.provider.assert_not_called()

    def test_invalid_url_and_provider_failure_do_not_create_sessions(self):
        self.assertEqual(self.verify(user_json_url="http://127.0.0.1/private").status_code, 400)
        self.provider.assert_not_called()
        for exception, status in [(InvalidPhoneEmailVerification, 400), (PhoneEmailUnavailable, 502)]:
            self.provider.side_effect = exception
            self.assertEqual(self.verify().status_code, status)
            self.assertNotIn("_auth_user_id", self.client.session)
        self.assertFalse(PhoneEmailVerificationReceipt.objects.exists())

    def test_widget_requires_attempt_and_allows_only_same_origin_embedding(self):
        self.assertEqual(self.client.get(reverse("accounts:phone_email_widget")).status_code, 400)
        response = self.client.get(self.start()["widget_url"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertContains(response, 'data-client-id="11801880840478663699"')
        self.assertNotContains(response, "Verification Successfull")

    def test_config_and_disabled_integration(self):
        url = reverse("accounts:phone_login_config")
        self.assertTrue(self.client.get(url).json()["phone_email_enabled"])
        with override_settings(PHONE_EMAIL_CLIENT_ID=""):
            self.assertFalse(self.client.get(url).json()["phone_email_enabled"])
            self.assertEqual(self.client.post(reverse("accounts:phone_email_start")).status_code, 503)
            self.assertEqual(self.client.post(reverse("accounts:phone_email_verify")).status_code, 503)

    def test_csrf_is_required_for_start_and_verification(self):
        client = Client(enforce_csrf_checks=True)
        for path in ("accounts:phone_email_start", "accounts:phone_email_verify", "wholesale:phone_email_start", "wholesale:phone_email_verify"):
            self.assertEqual(client.post(reverse(path)).status_code, 403)
