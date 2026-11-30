from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import PhoneOTPChallenge
from apps.accounts.otp.providers.base import (
    BaseOTPProvider,
    OTPDeliveryResult,
)
from apps.wholesale.models import WholesaleAccount


User = get_user_model()


class ViewRecordingOTPProvider(BaseOTPProvider):
    provider_name = "view-test"
    deliveries = []

    def send(
        self,
        *,
        phone_number: str,
        code: str,
        purpose: str,
    ) -> OTPDeliveryResult:
        self.__class__.deliveries.append(
            {
                "phone_number": phone_number,
                "code": code,
                "purpose": purpose,
            }
        )

        return OTPDeliveryResult(
            message_id=f"view-test-{len(self.deliveries)}"
        )


@override_settings(
    PHONE_OTP_PROVIDER=(
        "apps.accounts.tests.test_phone_auth_views."
        "ViewRecordingOTPProvider"
    ),
    PHONE_OTP_RESEND_SECONDS=0,
)
class PhoneAuthenticationViewTests(TestCase):
    phone_number = "9876543210"

    def setUp(self):
        ViewRecordingOTPProvider.deliveries.clear()

    def request_otp(self, url_name):
        response = self.client.post(
            reverse(url_name),
            {"phone_number": self.phone_number},
        )

        self.assertEqual(response.status_code, 201)

        return (
            response.json()["challenge_id"],
            ViewRecordingOTPProvider.deliveries[-1]["code"],
        )

    def test_retail_otp_creates_user_without_wholesale_account(self):
        challenge_id, code = self.request_otp(
            "accounts:phone_otp_request"
        )

        response = self.client.post(
            reverse("accounts:phone_otp_verify"),
            {
                "challenge_id": challenge_id,
                "code": code,
                "full_name": "Test Customer",
            },
        )

        self.assertEqual(response.status_code, 200)

        user = User.objects.get(
            phone_number="+919876543210"
        )

        self.assertTrue(user.phone_verified)
        self.assertEqual(user.get_full_name(), "Test Customer")
        self.assertFalse(user.has_usable_password())
        self.assertFalse(
            WholesaleAccount.objects.filter(user=user).exists()
        )
        self.assertEqual(
            str(user.pk),
            self.client.session["_auth_user_id"],
        )

    def test_login_requires_existing_account_and_preserves_its_name(self):
        user = User.objects.create_user(username="returning", phone_number="+919876543210", first_name="Original", last_name="Customer")
        challenge_id, code = self.request_otp("accounts:phone_otp_request")
        response = self.client.post(reverse("accounts:phone_otp_verify"), {
            "challenge_id": challenge_id, "code": code, "auth_action": "login", "full_name": "Changed Name",
        })
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.get_full_name(), "Original Customer")
        self.assertFalse(response.json()["user_created"])

    def test_login_does_not_create_an_unknown_account(self):
        challenge_id, code = self.request_otp("accounts:phone_otp_request")
        response = self.client.post(reverse("accounts:phone_otp_verify"), {
            "challenge_id": challenge_id, "code": code, "auth_action": "login",
        })
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "account_not_found")
        self.assertFalse(User.objects.exists())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_signup_does_not_replace_an_existing_customer(self):
        user = User.objects.create_user(username="returning", phone_number="+919876543210", first_name="Original")
        challenge_id, code = self.request_otp("accounts:phone_otp_request")
        response = self.client.post(reverse("accounts:phone_otp_verify"), {
            "challenge_id": challenge_id, "code": code, "auth_action": "signup", "full_name": "Replacement",
        })
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "account_exists")
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Original")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_signup_creates_new_customer_with_name(self):
        challenge_id, code = self.request_otp("accounts:phone_otp_request")
        response = self.client.post(reverse("accounts:phone_otp_verify"), {
            "challenge_id": challenge_id, "code": code, "auth_action": "signup", "full_name": "New Customer",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["user_created"])
        self.assertEqual(User.objects.get().get_full_name(), "New Customer")

    def test_retail_name_is_required_without_consuming_the_otp(self):
        challenge_id, code = self.request_otp("accounts:phone_otp_request")
        for name in (None, "", "   \t ", "A" * 151):
            with self.subTest(name=name):
                payload = {"challenge_id": challenge_id, "code": code}
                if name is not None:
                    payload["full_name"] = name
                response = self.client.post(reverse("accounts:phone_otp_verify"), payload)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["code"], "invalid_name")
                self.assertFalse(User.objects.filter(phone_number="+919876543210").exists())
                self.assertNotIn("_auth_user_id", self.client.session)
                self.assertIsNone(PhoneOTPChallenge.objects.get(pk=challenge_id).consumed_at)

        response = self.client.post(reverse("accounts:phone_otp_verify"), {
            "challenge_id": challenge_id, "code": code, "full_name": "  Ananya   Roy Chowdhury  ",
        })
        self.assertEqual(response.status_code, 200)
        user = User.objects.get(phone_number="+919876543210")
        self.assertEqual(user.first_name, "Ananya")
        self.assertEqual(user.last_name, "Roy Chowdhury")
        session_user = self.client.get(reverse("accounts:session")).json()["user"]
        self.assertEqual(session_user["first_name"], "Ananya")
        self.assertEqual(session_user["last_name"], "Roy Chowdhury")

    def test_existing_name_changes_only_after_a_valid_otp(self):
        user = User.objects.create_user(
            username="named-customer", phone_number="+919876543210",
            first_name="Original", last_name="Customer",
        )
        challenge_id, code = self.request_otp("accounts:phone_otp_request")
        invalid_code = "000000" if code != "000000" else "111111"
        response = self.client.post(reverse("accounts:phone_otp_verify"), {
            "challenge_id": challenge_id, "code": invalid_code, "full_name": "অনন্যা",
        })
        self.assertEqual(response.status_code, 400)
        user.refresh_from_db()
        self.assertEqual(user.get_full_name(), "Original Customer")
        self.assertNotIn("_auth_user_id", self.client.session)

        response = self.client.post(reverse("accounts:phone_otp_verify"), {
            "challenge_id": challenge_id, "code": code, "full_name": "অনন্যা",
        })
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "অনন্যা")
        self.assertEqual(user.last_name, "")
        self.assertEqual(User.objects.filter(phone_number="+919876543210").count(), 1)

    def test_wholesale_otp_creates_reference_id(self):
        challenge_id, code = self.request_otp(
            "wholesale:phone_otp_request"
        )

        response = self.client.post(
            reverse("wholesale:phone_otp_verify"),
            {
                "challenge_id": challenge_id,
                "code": code,
            },
        )

        self.assertEqual(response.status_code, 200)

        user = User.objects.get(
            phone_number="+919876543210"
        )
        account = WholesaleAccount.objects.get(user=user)

        self.assertTrue(
            account.reference_id.startswith("CHA-WH-")
        )
        self.assertEqual(
            response.json()["redirect_url"],
            reverse("wholesale:status"),
        )

    def test_retail_and_wholesale_login_reuse_same_user(self):
        retail_id, retail_code = self.request_otp(
            "accounts:phone_otp_request"
        )

        self.client.post(
            reverse("accounts:phone_otp_verify"),
            {
                "challenge_id": retail_id,
                "code": retail_code,
                "full_name": "Test Customer",
            },
        )

        self.client.logout()

        wholesale_id, wholesale_code = self.request_otp(
            "wholesale:phone_otp_request"
        )

        self.client.post(
            reverse("wholesale:phone_otp_verify"),
            {
                "challenge_id": wholesale_id,
                "code": wholesale_code,
            },
        )

        self.assertEqual(
            User.objects.filter(
                phone_number="+919876543210"
            ).count(),
            1,
        )
        self.assertEqual(
            WholesaleAccount.objects.count(),
            1,
        )

    def test_retail_otp_cannot_verify_wholesale_login(self):
        challenge_id, code = self.request_otp(
            "accounts:phone_otp_request"
        )

        wrong_endpoint_response = self.client.post(
            reverse("wholesale:phone_otp_verify"),
            {
                "challenge_id": challenge_id,
                "code": code,
                "full_name": "Test Customer",
            },
        )

        self.assertEqual(
            wrong_endpoint_response.status_code,
            400,
        )

        correct_response = self.client.post(
            reverse("accounts:phone_otp_verify"),
            {
                "challenge_id": challenge_id,
                "code": code,
                "full_name": "Test Customer",
            },
        )

        self.assertEqual(correct_response.status_code, 200)

    def test_approved_wholesale_account_redirects_to_dashboard(self):
        user = User.objects.create_user(
            username="existing-wholesale-user",
            phone_number="+919876543210",
            phone_verified=True,
        )
        WholesaleAccount.objects.create(
            user=user,
            status=WholesaleAccount.Status.APPROVED,
        )

        challenge_id, code = self.request_otp(
            "wholesale:phone_otp_request"
        )

        response = self.client.post(
            reverse("wholesale:phone_otp_verify"),
            {
                "challenge_id": challenge_id,
                "code": code,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["redirect_url"],
            reverse("wholesale:dashboard"),
        )

    def test_staff_account_cannot_use_public_phone_login(self):
        User.objects.create_superuser(
            username="site-owner",
            email="owner@example.com",
            password="strong-test-password",
            phone_number="+919876543210",
            phone_verified=True,
        )

        challenge_id, code = self.request_otp(
            "accounts:phone_otp_request"
        )

        response = self.client.post(
            reverse("accounts:phone_otp_verify"),
            {
                "challenge_id": challenge_id,
                "code": code,
                "full_name": "Test Customer",
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertNotIn(
            "_auth_user_id",
            self.client.session,
        )
