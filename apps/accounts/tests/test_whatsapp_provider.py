import io
import json
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import PhoneOTPChallenge
from apps.accounts.otp.providers.whatsapp import MetaWhatsAppOTPProvider, WhatsAppDeliveryError

CONFIG = {
    "WHATSAPP_ACCESS_TOKEN": "test-token-never-log", "WHATSAPP_PHONE_NUMBER_ID": "123456789",
    "WHATSAPP_API_VERSION": "v27.0", "WHATSAPP_OTP_TEMPLATE_NAME": "login_code",
    "WHATSAPP_TEMPLATE_LANGUAGE": "en_US", "WHATSAPP_TIMEOUT_SECONDS": 10,
    "PHONE_OTP_PROVIDER": "apps.accounts.otp.providers.whatsapp.MetaWhatsAppOTPProvider",
}


@override_settings(**CONFIG)
class WhatsAppProviderTests(SimpleTestCase):
    @patch("apps.accounts.otp.providers.whatsapp.urlopen")
    def test_authenticated_template_request_and_message_id(self, opened):
        opened.return_value.__enter__.return_value.read.return_value = b'{"messages":[{"id":"wamid.test"}]}'
        result = MetaWhatsAppOTPProvider().send(phone_number="9876543210", code="123456", purpose="retail_login")
        request = opened.call_args.args[0]
        self.assertEqual(request.full_url, "https://graph.facebook.com/v27.0/123456789/messages")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token-never-log")
        self.assertEqual(opened.call_args.kwargs["timeout"], 10)
        payload = json.loads(request.data)
        self.assertEqual(payload["to"], "919876543210")
        self.assertEqual(payload["template"]["name"], "login_code")
        self.assertEqual(payload["template"]["components"][0]["parameters"][0]["text"], "123456")
        self.assertEqual(payload["template"]["components"][1]["sub_type"], "url")
        self.assertEqual(payload["template"]["components"][1]["parameters"][0]["text"], "123456")
        self.assertEqual(result.message_id, "wamid.test")

    @patch("apps.accounts.otp.providers.whatsapp.urlopen")
    def test_missing_and_malformed_settings_fail_before_network(self, opened):
        for config in [{"WHATSAPP_ACCESS_TOKEN": ""}, {"WHATSAPP_PHONE_NUMBER_ID": "../messages"},
                       {"WHATSAPP_API_VERSION": "../../invalid"}, {"WHATSAPP_OTP_TEMPLATE_NAME": "Bad Name"}]:
            with self.subTest(config=config), override_settings(**config), self.assertRaises(ImproperlyConfigured):
                MetaWhatsAppOTPProvider().send(phone_number="9876543210", code="123456", purpose="retail_login")
        opened.assert_not_called()

    @patch("apps.accounts.otp.providers.whatsapp.urlopen")
    def test_http_network_and_invalid_responses_do_not_report_success(self, opened):
        for error in [HTTPError("https://graph.facebook.com/", 401, "secret", {}, io.BytesIO(b"test-token-never-log 123456")),
                      URLError("test-token-never-log 123456"), TimeoutError("123456")]:
            with self.subTest(error=type(error).__name__):
                opened.side_effect = error
                with self.assertRaises(WhatsAppDeliveryError) as result:
                    MetaWhatsAppOTPProvider().send(phone_number="9876543210", code="123456", purpose="retail_login")
                self.assertNotIn("test-token", str(result.exception))
                self.assertNotIn("123456", str(result.exception))
        opened.side_effect = None
        for body in [b"not-json", b"{}", b'{"messages":[{"id":""}]}', b'{"messages":[{"id":"wamid.x","message_status":"rejected"}]}']:
            with self.subTest(body=body):
                opened.return_value.__enter__.return_value.read.return_value = body
                with self.assertRaises(WhatsAppDeliveryError):
                    MetaWhatsAppOTPProvider().send(phone_number="9876543210", code="123456", purpose="retail_login")


@override_settings(**CONFIG, DEBUG=False)
class WhatsAppLoginTests(TestCase):
    @patch("apps.accounts.otp.providers.whatsapp.urlopen")
    def test_both_login_modes_use_whatsapp_and_never_expose_the_code(self, opened):
        opened.return_value.__enter__.return_value.read.return_value = b'{"messages":[{"id":"wamid.login"}]}'
        for path in [reverse("accounts:phone_otp_request"), "/backend/wholesale/auth/phone/request/"]:
            response = self.client.post(path, {"phone_number": "9876543210"})
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json()["delivery_channel"], "whatsapp")
            self.assertNotIn("development_otp", response.json())
            challenge = PhoneOTPChallenge.objects.get(pk=response.json()["challenge_id"])
            self.assertEqual(challenge.provider_name, "meta_whatsapp")
            self.assertEqual(challenge.provider_message_id, "wamid.login")
            code = json.loads(opened.call_args.args[0].data)["template"]["components"][0]["parameters"][0]["text"]
            self.assertNotEqual(challenge.code_digest, code)
            verified = self.client.post(path.replace("/request/", "/verify/"), {
                "challenge_id": response.json()["challenge_id"], "code": code, "full_name": "Test Customer",
            })
            self.assertEqual(verified.status_code, 200)
            current = self.client.get(reverse("accounts:session")).json()
            self.assertTrue(current["authenticated"])
            self.assertEqual(current["account_mode"], "wholesale" if "/wholesale/" in path else "retail")
            self.client.logout()

    @patch("apps.accounts.otp.providers.whatsapp.urlopen", side_effect=URLError("private-token-and-code"))
    def test_provider_failure_is_a_safe_retryable_login_error(self, opened):
        response = self.client.post(reverse("accounts:phone_otp_request"), {"phone_number": "9876543210"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "otp_delivery_failed")
        self.assertNotContains(response, "private-token", status_code=503)
