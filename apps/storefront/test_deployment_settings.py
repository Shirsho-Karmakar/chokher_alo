"""Exercise a clean hosting environment without reading local credentials."""
import json
import os
import subprocess
import sys

from django.conf import settings
from django.test import SimpleTestCase


class DeploymentSettingsTests(SimpleTestCase):
    def test_preview_cannot_run_opt_in_production_migrations(self):
        result = subprocess.run(
            ["bash", "scripts/build-vercel.sh"], cwd=settings.BASE_DIR,
            env={**os.environ, "CHOKHER_ALO_MIGRATE_DATABASE": "1", "VERCEL_ENV": "preview"},
            text=True, capture_output=True, timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("explicitly requested production deployment", result.stderr)

    def load_settings(self, **values):
        environment = {
            key: value for key, value in os.environ.items()
            if not key.startswith(("DB_", "DATABASE_", "DJANGO_", "BLOB_", "PHONE_EMAIL_", "VERCEL_"))
        }
        environment.update({"DJANGO_SECRET_KEY": "deployment-test-secret", "DJANGO_DEBUG": "False", **values})
        script = """
import json
from unittest.mock import patch
with patch('environ.Env.read_env'):
    import os
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings.production'
    import django
    django.setup()
    from config.settings import production as production
database = production.DATABASES['default']
print(json.dumps({
    'engine': database['ENGINE'], 'name': database['NAME'],
    'host': database['HOST'], 'connection_age': database['CONN_MAX_AGE'],
    'debug': production.DEBUG, 'phone_email': production.PHONE_EMAIL_CLIENT_ID,
    'sslmode': database.get('OPTIONS', {}).get('sslmode'),
    'allowed_hosts': production.ALLOWED_HOSTS,
}))
"""
        result = subprocess.run(
            [sys.executable, "-c", script], cwd=settings.BASE_DIR, env=environment,
            text=True, capture_output=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_production_boots_with_database_url_without_local_database_fields(self):
        result = self.load_settings(
            DATABASE_URL="postgresql://deployment_test@db.example.test:5432/deployment_test?sslmode=require",
            PHONE_EMAIL_CLIENT_ID="11801880840478663699",
        )
        self.assertEqual(result, {
            "engine": "django.db.backends.postgresql", "name": "deployment_test",
            "host": "db.example.test", "connection_age": 0, "debug": False,
            "phone_email": "11801880840478663699", "sslmode": "require",
            "allowed_hosts": ["localhost", "127.0.0.1"],
        })

    def test_existing_named_database_configuration_still_boots(self):
        result = self.load_settings(DB_NAME="local_test", DB_USER="local_test", DB_PASSWORD="local_test")
        self.assertEqual(result["name"], "local_test")
        self.assertEqual(result["host"], "127.0.0.1")
        self.assertFalse(result["debug"])

    def test_deployment_hosts_are_explicitly_allowed_without_a_vercel_wildcard(self):
        result = self.load_settings(
            DATABASE_URL="postgresql://deployment_test@db.example.test:5432/deployment_test",
            DJANGO_ALLOWED_HOSTS="shop.example.test",
            VERCEL_URL="chokher-build-team.vercel.app",
            VERCEL_BRANCH_URL="chokher-git-main-team.vercel.app",
            VERCEL_PROJECT_PRODUCTION_URL="chokher-alo-store.vercel.app",
        )
        self.assertEqual(result['allowed_hosts'], [
            'shop.example.test', 'chokher-build-team.vercel.app',
            'chokher-git-main-team.vercel.app', 'chokher-alo-store.vercel.app',
        ])

    def test_private_storage_uses_the_installed_pinned_sdk(self):
        # Import the real package used by config.storage, not a fake API. The
        # previous production SDK lacked BlobClient despite the local tests passing.
        from vercel.blob import BlobClient
        from config.storage import VercelPrivateBlobStorage
        self.assertTrue(callable(BlobClient))
        self.assertTrue(issubclass(VercelPrivateBlobStorage, __import__('django.core.files.storage', fromlist=['Storage']).Storage))
