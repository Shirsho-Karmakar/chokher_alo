import base64
import io
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

@override_settings(RAZORPAY_KEY_ID="rzp_test_setup", RAZORPAY_KEY_SECRET="private-test-secret",
                   RAZORPAY_WEBHOOK_SECRET="webhook-test-secret", RAZORPAY_API_BASE_URL="https://api.razorpay.com/v1")
class PaymentSetupTests(SimpleTestCase):
    @patch("apps.retail_orders.razorpay_gateway.urlopen")
    def test_verification_uses_basic_auth_and_read_only_get(self, opened):
        opened.return_value.__enter__.return_value.read.return_value = b'{"items":[]}'
        output = io.StringIO()
        call_command("check_payment_setup", verify_auth=True, stdout=output)
        request = opened.call_args.args[0]
        self.assertEqual(request.method, "GET")
        self.assertIsNone(request.data)
        self.assertEqual(request.full_url, "https://api.razorpay.com/v1/orders?count=1")
        expected = base64.b64encode(b"rzp_test_setup:private-test-secret").decode()
        self.assertEqual(request.get_header("Authorization"), "Basic " + expected)
        self.assertNotIn("private-test-secret", output.getvalue())

    @override_settings(RAZORPAY_WEBHOOK_SECRET="")
    def test_missing_webhook_secret_is_reported_without_network(self):
        with patch("apps.retail_orders.razorpay_gateway.urlopen") as opened:
            with self.assertRaisesMessage(CommandError, "RAZORPAY_WEBHOOK_SECRET"):
                call_command("check_payment_setup", stdout=io.StringIO())
            opened.assert_not_called()

    @override_settings(RAZORPAY_API_BASE_URL="https://example.com")
    def test_real_auth_check_does_not_send_credentials_to_custom_hosts(self):
        with self.assertRaisesMessage(CommandError, "official Razorpay API"):
            call_command("check_payment_setup", verify_auth=True)
