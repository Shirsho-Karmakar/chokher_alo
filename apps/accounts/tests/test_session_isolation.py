from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.contrib.sessions.backends.base import UpdateError
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .test_phone_auth_views import ViewRecordingOTPProvider


@override_settings(
    PHONE_OTP_PROVIDER="apps.accounts.tests.test_phone_auth_views.ViewRecordingOTPProvider",
    PHONE_OTP_RESEND_SECONDS=0,
)
class IndependentSessionTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.admin = get_user_model().objects.create_superuser(
            username="session-test-admin", password="test-admin-password",
        )
        ViewRecordingOTPProvider.deliveries.clear()

    def customer_login(self, phone="9876543210"):
        self.client.get("/backend/auth/csrf/")
        token = self.client.cookies[settings.CSRF_COOKIE_NAME].value
        sent = self.client.post("/backend/auth/phone/request/", {
            "phone_number": phone,
        }, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(sent.status_code, 201)
        verified = self.client.post("/backend/auth/phone/verify/", {
            "challenge_id": sent.json()["challenge_id"],
            "full_name": "Test Customer",
            "code": ViewRecordingOTPProvider.deliveries[-1]["code"],
        }, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(verified.status_code, 200)
        return get_user_model().objects.get(phone_number=verified.json()["phone_number"])

    def admin_login(self, token=None):
        if token is None:
            self.client.get("/admin/login/")
            token = self.client.cookies[settings.ADMIN_CSRF_COOKIE_NAME].value
        response = self.client.post("/admin/login/", {
            "username": self.admin.username, "password": "test-admin-password",
            "csrfmiddlewaretoken": token, "next": "/admin/",
        })
        self.assertRedirects(response, "/admin/", fetch_redirect_response=False)
        self.assertIn(settings.ADMIN_SESSION_COOKIE_NAME, response.cookies)
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)

    def assert_customer(self, user):
        response = self.client.get("/backend/auth/session/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["authenticated"])
        self.assertEqual(response.json()["user"]["id"], user.pk)
        self.assertEqual(response.json()["user"]["phone_number"], user.phone_number)

    def test_admin_login_does_not_replace_customer_or_rotate_customer_csrf(self):
        user = self.customer_login()
        customer_cookie = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        csrf = self.client.cookies[settings.CSRF_COOKIE_NAME].value
        self.admin_login()
        self.assertEqual(self.client.cookies[settings.SESSION_COOKIE_NAME].value, customer_cookie)
        self.assertEqual(self.client.cookies[settings.CSRF_COOKIE_NAME].value, csrf)
        self.assert_customer(user)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        # Customer POSTs remain valid after the independent admin CSRF rotation.
        response = self.client.post("/backend/auth/logout/", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_customer_login_and_logout_do_not_replace_admin(self):
        self.admin_login()
        admin_cookie = self.client.cookies[settings.ADMIN_SESSION_COOKIE_NAME].value
        admin_csrf = self.client.cookies[settings.ADMIN_CSRF_COOKIE_NAME].value
        user = self.customer_login()
        self.assert_customer(user)
        self.assertEqual(self.client.cookies[settings.ADMIN_SESSION_COOKIE_NAME].value, admin_cookie)
        self.assertEqual(self.client.cookies[settings.ADMIN_CSRF_COOKIE_NAME].value, admin_csrf)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        response = self.client.post("/backend/auth/logout/", HTTP_X_CSRFTOKEN=self.client.cookies[settings.CSRF_COOKIE_NAME].value)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.client.get("/backend/auth/session/").json()["authenticated"])
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_admin_logout_does_not_end_customer_session(self):
        user = self.customer_login()
        self.admin_login()
        response = self.client.post("/admin/logout/", {
            "csrfmiddlewaretoken": self.client.cookies[settings.ADMIN_CSRF_COOKIE_NAME].value,
        })
        self.assertEqual(response.status_code, 200)
        self.assert_customer(user)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_admin_form_opened_before_customer_login_remains_valid(self):
        self.client.get("/admin/login/")
        admin_token = self.client.cookies[settings.ADMIN_CSRF_COOKIE_NAME].value
        user = self.customer_login()
        self.admin_login(token=admin_token)
        self.assert_customer(user)

    def test_staff_apis_use_admin_session_even_with_customer_logged_in(self):
        self.admin_login()
        user = self.customer_login()
        for path in ("/backend/retail/staff/orders/", "/backend/api/wholesale/staff/orders/"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, response.content)
            self.assertIn("application/json", response["Content-Type"])
        self.assert_customer(user)

    def test_customer_session_cannot_authenticate_staff_api(self):
        self.customer_login()
        response = self.client.get("/backend/retail/staff/orders/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "authentication_required")

    def test_staff_api_posts_use_admin_csrf_with_both_accounts_logged_in(self):
        self.customer_login()
        self.admin_login()
        for prefix in ("/backend/retail/staff/", "/backend/api/wholesale/staff/"):
            path = prefix + "orders/missing-order/start-processing/"
            rejected = self.client.post(path, HTTP_X_CSRFTOKEN=self.client.cookies[settings.CSRF_COOKIE_NAME].value)
            self.assertEqual(rejected.status_code, 403)
            accepted = self.client.post(path, HTTP_X_CSRFTOKEN=self.client.cookies[settings.ADMIN_CSRF_COOKIE_NAME].value)
            # The token and staff authorization pass; this test order does not exist.
            self.assertEqual(accepted.status_code, 404)

    @override_settings(SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True)
    def test_admin_cookie_renaming_preserves_secure_flags(self):
        self.admin_login()
        for name in (settings.ADMIN_SESSION_COOKIE_NAME, settings.ADMIN_CSRF_COOKIE_NAME):
            self.assertTrue(self.client.cookies[name]["secure"])

    def test_fifteen_minutes_idle_does_not_expire_either_login(self):
        user = self.customer_login()
        self.admin_login()
        later = timezone.now() + timedelta(minutes=16)
        with patch("django.utils.timezone.now", return_value=later):
            self.assert_customer(user)
            self.assertEqual(self.client.get("/admin/").status_code, 200)

    @override_settings(SESSION_COOKIE_AGE=600, ADMIN_SESSION_COOKIE_AGE=1800)
    def test_reads_renew_independent_cookie_and_database_expiry(self):
        self.customer_login()
        self.admin_login()
        for path, cookie_name, age in (
            ("/backend/auth/session/", settings.SESSION_COOKIE_NAME, 600),
            ("/admin/", settings.ADMIN_SESSION_COOKIE_NAME, 1800),
        ):
            old_expiry = timezone.now() + timedelta(seconds=20)
            key = self.client.cookies[cookie_name].value
            Session.objects.filter(session_key=key).update(expire_date=old_expiry)
            response = self.client.get(path)
            self.assertEqual(response.cookies[cookie_name]["max-age"], age)
            self.assertTrue(response.cookies[cookie_name]["httponly"])
            self.assertEqual(response.cookies[cookie_name]["samesite"], "Lax")
            remaining = (Session.objects.get(session_key=key).expire_date - timezone.now()).total_seconds()
            self.assertGreater(remaining, age - 5)
            self.assertLessEqual(remaining, age)

    def test_expired_customer_session_returns_json_and_keeps_admin(self):
        self.customer_login()
        self.admin_login()
        key = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        Session.objects.filter(session_key=key).update(expire_date=timezone.now() - timedelta(seconds=1))
        response = self.client.get("/backend/retail/orders/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "authentication_required")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertFalse(self.client.get("/backend/auth/session/").json()["authenticated"])
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_expired_admin_session_keeps_customer(self):
        user = self.customer_login()
        self.admin_login()
        key = self.client.cookies[settings.ADMIN_SESSION_COOKIE_NAME].value
        Session.objects.filter(session_key=key).update(expire_date=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.assert_customer(user)

    def test_old_shared_session_cookie_is_not_reused(self):
        self.customer_login()
        self.client.cookies["sessionid"] = self.client.cookies.pop(settings.SESSION_COOKIE_NAME).value
        self.assertFalse(self.client.get("/backend/auth/session/").json()["authenticated"])
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_admin_csrf_token_does_not_authorize_customer_post(self):
        self.customer_login()
        self.admin_login()
        token = self.client.cookies[settings.ADMIN_CSRF_COOKIE_NAME].value
        self.assertEqual(self.client.post("/backend/auth/logout/", HTTP_X_CSRFTOKEN=token).status_code, 403)

    def test_concurrent_logout_returns_json_without_recreating_or_deleting_cookie(self):
        self.customer_login()
        key = self.client.cookies[settings.SESSION_COOKIE_NAME].value

        def deleted_session(*args, **kwargs):
            Session.objects.filter(session_key=key).delete()
            raise UpdateError

        with patch("django.contrib.sessions.backends.db.SessionStore.save", side_effect=deleted_session):
            response = self.client.get("/backend/auth/session/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "authentication_required")
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)
        self.assertFalse(Session.objects.filter(session_key=key).exists())

    def test_admin_session_renewal_race_redirects_without_touching_customer_cookie(self):
        user = self.customer_login()
        self.admin_login()
        with patch("django.contrib.sessions.backends.db.SessionStore.save", side_effect=UpdateError):
            response = self.client.get("/admin/")
        self.assertRedirects(response, "/admin/login/?next=%2Fadmin%2F", fetch_redirect_response=False)
        self.assertNotIn(settings.ADMIN_SESSION_COOKIE_NAME, response.cookies)
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)
        self.assert_customer(user)
