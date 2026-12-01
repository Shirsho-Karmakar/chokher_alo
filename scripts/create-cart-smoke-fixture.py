"""Create a short-lived, isolated login for an explicitly requested hosted check.

No public endpoint is added. The bearer credential is written only to private
storage; the operator must remove the fixture, session and account after use.
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
nonce = os.environ.get('CHOKHER_ALO_CART_SMOKE_NONCE', '')
if os.environ.get('VERCEL_ENV') != 'production' or not re.fullmatch(r'[a-f0-9]{32}', nonce):
    raise SystemExit('Requires an explicit production cart smoke-check nonce.')

import django
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.sessions.backends.db import SessionStore
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.test import RequestFactory

storage = storages['default']
if storage.__class__.__name__ != 'VercelPrivateBlobStorage':
    raise SystemExit('Cart verification credentials require private Blob storage.')
user = get_user_model().objects.create_user(username='deployment_cart_' + nonce, first_name='Deployment check')
session = None
try:
    request = RequestFactory().get('/')
    request.session = SessionStore()
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    request.session['account_mode'] = 'retail'
    request.session.set_expiry(600)
    request.session.save()
    session = request.session
    payload = json.dumps({
        'user_id': user.pk, 'username': user.username,
        'cookie_name': settings.SESSION_COOKIE_NAME, 'session_key': session.session_key,
    }).encode()
    storage.save('deployment-checks/cart-' + nonce + '.json', ContentFile(payload))
except Exception:
    if session is not None:
        session.delete()
    user.delete()
    raise
print('Isolated cart verification login stored privately; expires in 10 minutes.')
