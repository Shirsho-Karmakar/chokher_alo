"""Verify connected database/media without customer writes or OTP messages.

Run via `vercel env run` for the explicitly selected production project.
Never print credentials or customer details.
"""
import os
import sys
import uuid
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.production')

import django
django.setup()

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from PIL import Image
from apps.catalog.models import ProductImage
from apps.prescriptions.models import Prescription

if not settings.PHONE_EMAIL_CLIENT_ID or settings.STOREFRONT_DEMO_CATALOG:
    raise RuntimeError('Live Phone.Email/catalogue configuration is incomplete.')
executor = MigrationExecutor(connection)
if executor.migration_plan(executor.loader.graph.leaf_nodes()):
    raise RuntimeError('Database migrations are pending.')
storage = storages['default']
if storage.__class__.__name__ != 'VercelPrivateBlobStorage':
    raise RuntimeError('Durable private media storage is not enabled.')

image_count = 0
for image in ProductImage.objects.all().iterator():
    with storage.open(image.image.name, 'rb') as file:
        content = file.read()
    with Image.open(BytesIO(content)) as photo:
        photo.verify()
    image_count += 1

prescription_count = 0
for prescription in Prescription.objects.exclude(prescription_file='').iterator():
    if not storage.exists(prescription.prescription_file.name):
        raise RuntimeError('A saved prescription upload is missing from private storage.')
    prescription_count += 1

probe_name = 'deployment-checks/' + uuid.uuid4().hex + '.txt'
probe_content = b'Chokher Alo deployment storage verification'
saved_name = storage.save(probe_name, ContentFile(probe_content))
try:
    with storage.open(saved_name, 'rb') as file:
        if file.read() != probe_content:
            raise RuntimeError('Private upload round-trip failed.')
finally:
    storage.delete(saved_name)
if storage.exists(saved_name):
    raise RuntimeError('Temporary upload cleanup failed.')

print('Database: connected; schema current')
print(f'Catalogue images: {image_count} verified')
print(f'Prescription uploads: {prescription_count} present')
print('Private media upload/read/delete: verified')
print('Phone.Email: configured (SMS delivery requires a real-phone check)')
