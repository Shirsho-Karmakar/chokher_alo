import json
import os
import subprocess
import sys

from django.conf import settings
from django.test import SimpleTestCase


class PreviewSettingsTests(SimpleTestCase):
    def run_settings(self, key_id):
        return subprocess.run(
            [sys.executable, "-c", 'import json; from config.settings import preview as p; print(json.dumps({"key": p.RAZORPAY_KEY_ID, "secret": p.RAZORPAY_KEY_SECRET, "webhook": p.RAZORPAY_WEBHOOK_SECRET, "sample_data": p.STOREFRONT_SMOKE_TESTS}))'],
            cwd=settings.BASE_DIR, capture_output=True, text=True, timeout=10,
            env={**os.environ, "RAZORPAY_KEY_ID": key_id, "RAZORPAY_KEY_SECRET": " preview-secret ", "RAZORPAY_WEBHOOK_SECRET": " webhook "},
        )

    def test_manual_preview_restores_test_credentials_and_removes_whitespace(self):
        result = self.run_settings(" rzp_test_preview ")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"key": "rzp_test_preview", "secret": "preview-secret", "webhook": "webhook", "sample_data": True})

    def test_live_credentials_are_not_used_by_sample_data_preview(self):
        result = self.run_settings("rzp_live_example")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Razorpay test key", result.stderr)
