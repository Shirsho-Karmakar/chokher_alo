import json
from datetime import datetime, time, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.contrib.admin.models import DELETION, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.utils import timezone

from apps.accounts.tests.helpers import force_admin_login, force_customer_login
from apps.catalog.models import Brand, Colour, ProductDesign, ProductOffer, ProductVariant
from apps.locations.models import Address, ServiceablePincode
from apps.lenses.models import LensSpecification, LensVisionType, LensRefractiveIndex
from apps.prescriptions.models import Prescription, PrescriptionEyeValue, PrescriptionNotificationEvent
from apps.retail_cart.models import PoweredEyewearConfiguration, RetailCartItem
from apps.retail_cart.services import add_standard_offer, get_or_create_open_retail_cart
from apps.retail_orders.models import RetailCheckoutPolicy, RetailOrder, RetailStockReservation, StoreLocation
from apps.retail_orders.services import create_retail_checkout
from .resources import RESOURCES


class OwnerDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.owner = User.objects.create_superuser(username='dashboard-owner', password='owner-test-password')
        cls.staff = User.objects.create_user(username='dashboard-staff', is_staff=True)
        cls.staff.user_permissions.add(*Permission.objects.filter(codename__in=['change_retailorder', 'review_prescription']))
        cls.customer = User.objects.create_user(username='dashboard-customer', phone_number='+919876543210', phone_verified=True)
        cls.other = User.objects.create_user(username='other-customer')
        cls.prescription = Prescription.objects.create(user=cls.customer, prescription_file=SimpleUploadedFile('review.png', b'prescription-file', content_type='image/png'))
        cls.design = ProductDesign.objects.create(name='Dashboard Frame', kind='frame', status='active')
        colour = Colour.objects.create(name='Dashboard Black')
        cls.variant = ProductVariant.objects.create(design=cls.design, colour=colour, stock_mode='quantity', stock_quantity=30)
        cls.offer = ProductOffer.objects.create(variant=cls.variant, offer_type='frame_only', selling_price_including_gst=Decimal('500'), mrp_including_gst=Decimal('700'), gst_rate=Decimal('18'), status='available')
        RetailCheckoutPolicy.objects.create(name='Dashboard policy', cod_enabled=True, free_delivery_threshold_including_gst=Decimal('1000'))
        cls.store = StoreLocation.objects.create(code='MAIN', name='Main shop', address_line_1='1 Test Road', city='Kolkata', state='West Bengal', postal_code='700001', is_default_pickup=True)
        ServiceablePincode.objects.create(postal_code='700001', status='active', state='WB')
        cls.address = Address.objects.create(user=cls.customer, recipient_name='Dashboard Customer', phone_number=cls.customer.phone_number, address_line_1='1 Test Road', city='Kolkata', district='Kolkata', state='WB', postal_code='700001')

    def owner_login(self, client=None):
        force_admin_login(client or self.client, self.owner)

    def create_order(self, pickup=False, online=False):
        cart = get_or_create_open_retail_cart(user=self.customer)
        add_standard_offer(cart=cart, offer=self.offer, quantity=1)
        return create_retail_checkout(cart=cart,
            fulfillment_method='store_pickup' if pickup else 'delivery',
            payment_method='pay_at_store' if pickup else 'razorpay' if online else 'cod',
            shipping_address=None if pickup else self.address,
            billing_address=self.address).order

    def review_data(self, **extra):
        response = self.client.get(f'/admin-dashboard/prescriptions/{self.prescription.pk}/')
        return {'version': response.context['form'].initial['version'], 'status': 'approved', 'right-sphere': '-1.25', 'left-sphere': '-0.75', **extra}

    def test_dashboard_and_nested_routes_require_admin_identity_and_superuser(self):
        paths = ['/admin-dashboard', '/admin-dashboard/', '/admin-dashboard/orders/', '/admin-dashboard/prescriptions/', f'/admin-dashboard/prescriptions/{self.prescription.pk}/', f'/admin-dashboard/prescriptions/{self.prescription.pk}/file/', '/admin-dashboard/manage/brands/new/', '/admin-dashboard/activity/']
        for path in paths:
            self.assertEqual(self.client.get(path).status_code, 302, path)
            self.assertEqual(self.client.post(path, {}).status_code, 302, path)
        force_customer_login(self.client, self.customer)
        self.assertEqual(self.client.get('/admin-dashboard').status_code, 302)
        for user in [self.customer, self.staff]:
            force_admin_login(self.client, user)
            for path in paths:
                self.assertEqual(self.client.get(path).status_code, 403, path)
                self.assertEqual(self.client.post(path, {}).status_code, 403, path)
        self.owner_login()
        for path in paths:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn('no-store', response['Cache-Control'])
        self.owner.is_superuser = False
        self.owner.save()
        self.assertEqual(self.client.get('/admin-dashboard').status_code, 403)

    def test_admin_and_customer_sessions_remain_independent(self):
        force_customer_login(self.client, self.customer)
        customer_cookie = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        self.owner_login()
        self.assertContains(self.client.get('/admin-dashboard'), 'Your business at a glance')
        self.assertEqual(self.client.cookies[settings.SESSION_COOKIE_NAME].value, customer_cookie)
        self.assertEqual(self.client.get('/backend/auth/session/').json()['user']['id'], self.customer.pk)

    def test_review_saves_both_eyes_and_audits_before_and_after(self):
        self.owner_login()
        data = self.review_data(admin_notes='Private workshop note', customer_review_message='Ready to use.')
        response = self.client.post(f'/admin-dashboard/prescriptions/{self.prescription.pk}/', data)
        self.assertEqual(response.status_code, 302)
        self.prescription.refresh_from_db()
        self.assertEqual(self.prescription.status, 'approved')
        self.assertEqual(self.prescription.reviewed_by, self.owner)
        self.assertIsNotNone(self.prescription.reviewed_at)
        self.assertEqual(self.prescription.eye_values.get(eye='right').sphere, Decimal('-1.25'))
        audit = json.loads(LogEntry.objects.latest('pk').change_message)
        self.assertEqual(audit['before']['status'], 'pending')
        self.assertEqual(audit['after']['status'], 'approved')
        self.assertEqual(len(audit['after']['eye_values']), 2)
        force_customer_login(self.client, self.customer)
        customer_response = self.client.get(f'/backend/prescriptions/{self.prescription.pk}/')
        self.assertNotContains(customer_response, 'Private workshop note')

    def test_invalid_review_does_not_save_either_eye_or_status(self):
        self.owner_login()
        data = self.review_data(**{'right-axis': '181'})
        response = self.client.post(f'/admin-dashboard/prescriptions/{self.prescription.pk}/', data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'less than or equal to 180')
        self.prescription.refresh_from_db()
        self.assertEqual(self.prescription.status, 'pending')
        self.assertFalse(self.prescription.eye_values.exists())
        self.assertFalse(LogEntry.objects.exists())

    def test_stale_review_cannot_overwrite_newer_changes(self):
        self.owner_login()
        data = self.review_data()
        self.prescription.admin_notes = 'Newer review'
        self.prescription.save()
        self.assertEqual(self.client.post(f'/admin-dashboard/prescriptions/{self.prescription.pk}/', data).status_code, 409)
        self.prescription.refresh_from_db()
        self.assertEqual(self.prescription.admin_notes, 'Newer review')

    def test_rejection_requires_customer_explanation(self):
        self.owner_login()
        data = self.review_data(status='rejected')
        response = self.client.post(f'/admin-dashboard/prescriptions/{self.prescription.pk}/', data)
        self.assertContains(response, 'Explain to the customer')
        self.prescription.refresh_from_db()
        self.assertEqual(self.prescription.status, 'pending')

    def test_private_file_uses_dashboard_admin_session(self):
        self.owner_login()
        response = self.client.get(f'/admin-dashboard/prescriptions/{self.prescription.pk}/file/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['X-Frame-Options'], 'SAMEORIGIN')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(b''.join(response.streaming_content), b'prescription-file')

    def test_all_management_sections_and_forms_render(self):
        self.owner_login()
        for key in RESOURCES:
            self.assertEqual(self.client.get(f'/admin-dashboard/manage/{key}/').status_code, 200, key)
            self.assertEqual(self.client.get(f'/admin-dashboard/manage/{key}/new/').status_code, 200, key)
        for section in ['catalog', 'lenses', 'settings']:
            self.assertEqual(self.client.get(f'/admin-dashboard/sections/{section}/').status_code, 200)
        self.assertEqual(self.client.get('/admin-dashboard/manage/users/').status_code, 404)

    def test_management_saves_validates_audits_and_rejects_stale_updates(self):
        self.owner_login()
        response = self.client.post('/admin-dashboard/manage/brands/new/', {'name': 'Owner Brand', 'is_active': 'on'})
        self.assertEqual(response.status_code, 302)
        brand = Brand.objects.get(name='Owner Brand')
        path = f'/admin-dashboard/manage/brands/{brand.pk}/'
        token = self.client.get(path).context['version']
        brand.name = 'Changed elsewhere'
        brand.save()
        response = self.client.post(path, {'name': 'Stale overwrite', 'is_active': 'on', 'version': token})
        self.assertEqual(response.status_code, 409)
        brand.refresh_from_db()
        self.assertEqual(brand.name, 'Changed elsewhere')
        self.assertContains(self.client.get('/admin-dashboard/activity/'), 'Created Brands')

    def test_stock_cannot_drop_below_an_active_order_reservation(self):
        order = self.create_order(online=True)
        self.assertTrue(RetailStockReservation.objects.filter(order=order, status='active').exists())
        self.owner_login()
        path = f'/admin-dashboard/manage/variants/{self.variant.pk}/'
        response = self.client.get(path)
        data = {'design': self.design.pk, 'colour': self.variant.colour_id, 'stock_mode': 'quantity', 'stock_quantity': '0', 'manual_stock_status': 'available', 'is_active': 'on', 'version': response.context['version']}
        response = self.client.post(path, data)
        self.assertContains(response, 'Stock cannot be lower')
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 30)

    def test_offer_price_validation_and_existing_order_price_are_preserved(self):
        order = self.create_order()
        original_total = order.grand_total_including_gst
        self.owner_login()
        path = f'/admin-dashboard/manage/offers/{self.offer.pk}/'
        token = self.client.get(path).context['version']
        data = {'variant': self.variant.pk, 'offer_type': 'frame_only', 'mrp_including_gst': '700', 'selling_price_including_gst': '900', 'gst_rate': '18', 'status': 'available', 'is_active': 'on', 'version': token}
        response = self.client.post(path, data)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        self.offer.refresh_from_db()
        self.assertEqual(self.offer.selling_price_including_gst, Decimal('500'))
        data['selling_price_including_gst'] = '600'
        self.assertEqual(self.client.post(path, data).status_code, 302)
        self.offer.refresh_from_db()
        self.assertEqual(self.offer.selling_price_including_gst, Decimal('600'))
        order.refresh_from_db()
        self.assertEqual(order.grand_total_including_gst, original_total)
        self.assertEqual(order.items.first().unit_price_including_gst, Decimal('500'))

    def test_review_preserves_linked_order_snapshot_and_original_upload(self):
        item = self.link_prescription_to_order()
        original = item.configuration_snapshot.copy()
        original_file = self.prescription.prescription_file.name
        self.owner_login()
        data = self.review_data()
        self.assertEqual(self.client.post(f'/admin-dashboard/prescriptions/{self.prescription.pk}/', data).status_code, 302)
        item.refresh_from_db()
        self.prescription.refresh_from_db()
        self.assertEqual(item.configuration_snapshot, original)
        self.assertEqual(self.prescription.prescription_file.name, original_file)

    def link_prescription_to_order(self):
        order = self.create_order()
        item = order.items.first()
        lens_design = ProductDesign.objects.create(name='Snapshot lens', kind='lens', status='active')
        lens_variant = ProductVariant.objects.create(design=lens_design, colour=self.variant.colour)
        lens_offer = ProductOffer.objects.create(variant=lens_variant, offer_type='lens', selling_price_including_gst=Decimal('200'), mrp_including_gst=Decimal('200'), gst_rate=Decimal('18'), status='available', requires_prescription=True)
        item.lens = LensSpecification.objects.create(offer=lens_offer,
            vision_type=LensVisionType.objects.create(code='SV', name='Single vision'),
            refractive_index=LensRefractiveIndex.objects.create(value=Decimal('1.50')))
        item.item_type = 'powered_eyewear'
        item.prescription = self.prescription
        item.configuration_snapshot = {'prescription_values': {'right': '-2.00'}}
        item.save()
        return item

    def test_csrf_is_required_and_customer_token_cannot_authorize_dashboard(self):
        client = Client(enforce_csrf_checks=True)
        self.owner_login(client)
        force_customer_login(client, self.customer)
        client.get('/backend/auth/csrf/')
        client.get('/admin-dashboard/manage/brands/new/')
        data = {'name': 'CSRF Brand', 'is_active': 'on'}
        self.assertEqual(client.post('/admin-dashboard/manage/brands/new/', data).status_code, 403)
        self.assertEqual(client.post('/admin-dashboard/manage/brands/new/', data, HTTP_X_CSRFTOKEN=client.cookies[settings.CSRF_COOKIE_NAME].value).status_code, 403)
        self.assertEqual(client.post('/admin-dashboard/manage/brands/new/', data, HTTP_X_CSRFTOKEN=client.cookies[settings.ADMIN_CSRF_COOKIE_NAME].value).status_code, 302)

    def test_dispatch_updates_customer_tracking_without_private_notes(self):
        order = self.create_order()
        self.owner_login()
        path = f'/admin-dashboard/orders/{order.order_number}/'
        self.assertEqual(self.client.get(path).status_code, 200)
        for action in ['start_processing', 'mark_packed']:
            self.assertEqual(self.client.post(path, {'action': action, 'note': 'Private order note'}).status_code, 302)
        invalid = self.client.post(path, {'action': 'mark_shipped'})
        self.assertContains(invalid, 'This field is required')
        order.refresh_from_db()
        self.assertEqual(order.status, 'packed')
        self.assertEqual(self.client.post(path, {'action': 'mark_shipped', 'carrier_name': 'Test Courier', 'tracking_number': 'CA-TRACK-100', 'note': 'Private dispatch note'}).status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.status, 'shipped')
        self.assertIsNotNone(order.shipped_at)
        self.assertEqual(json.loads(LogEntry.objects.latest('pk').change_message)['summary'], 'Mark as dispatched')
        force_customer_login(self.client, self.customer)
        response = self.client.get(f'/backend/retail/orders/{order.order_number}/')
        self.assertEqual(response.status_code, 200)
        history = response.json()['order']['tracking_history']
        self.assertEqual(history[-1]['label'], 'Your order has left the shop.')
        self.assertEqual(set(history[-1]), {'status', 'label', 'created_at'})
        self.assertNotContains(response, 'Private dispatch note')
        self.assertNotContains(response, 'dashboard-owner')
        self.assertContains(response, 'CA-TRACK-100')
        force_customer_login(self.client, self.other)
        self.assertEqual(self.client.get(f'/backend/retail/orders/{order.order_number}/').status_code, 404)

    def test_order_actions_cannot_skip_workflow_or_manually_mark_online_payment(self):
        order = self.create_order()
        self.owner_login()
        path = f'/admin-dashboard/orders/{order.order_number}/'
        self.client.post(path, {'action': 'mark_delivered'})
        self.client.post(path, {'action': 'record_store_payment'})
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')
        self.assertNotEqual(order.payment_status, 'paid')

    def test_pickup_uses_collection_and_requires_store_payment(self):
        order = self.create_order(pickup=True)
        self.owner_login()
        path = f'/admin-dashboard/orders/{order.order_number}/'
        for action in ['start_processing', 'mark_ready_for_pickup', 'record_store_payment']:
            self.assertEqual(self.client.post(path, {'action': action, 'receipt_reference': 'STORE-100'}).status_code, 302)
        self.assertContains(self.client.get(path), 'Mark as collected')
        self.assertEqual(self.client.post(path, {'action': 'mark_delivered'}).status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.status, 'delivered')
        self.assertEqual(order.payment_status, 'paid')

    def test_analytics_aggregate_real_records_and_paid_value(self):
        self.create_order()
        paid = self.create_order(pickup=True)
        self.create_order(online=True)
        RetailOrder.objects.filter(pk=paid.pk).update(payment_status='paid')
        self.owner_login()
        response = self.client.get('/admin-dashboard?period=all')
        self.assertEqual(response.status_code, 200)
        analytics = response.context['analytics']
        charts = {chart['key']: chart for chart in analytics['charts']}
        self.assertEqual(charts['order-status']['total'], 3)
        self.assertEqual({segment['label']: segment['count'] for segment in charts['order-status']['segments']}, {'Awaiting payment': 1, 'Confirmed': 2})
        self.assertEqual(len(charts['payment-methods']['segments']), 3)
        self.assertEqual(charts['prescription-status']['total'], 1)
        self.assertEqual(analytics['paid_total'], paid.grand_total_including_gst)
        self.assertEqual(analytics['customer_count'], 1)
        self.assertIn('100.000000%', charts['order-status']['gradient'])
        self.assertContains(response, 'Store analytics')
        self.assertContains(response, 'role="img"', count=3)

    def test_analytics_use_local_calendar_boundaries_and_exclude_future_data(self):
        old = self.create_order()
        recent = self.create_order(pickup=True)
        today = timezone.localdate()
        boundary = timezone.make_aware(datetime.combine(today - timedelta(days=6), time.min))
        RetailOrder.objects.filter(pk=old.pk).update(created_at=boundary - timedelta(microseconds=1))
        RetailOrder.objects.filter(pk=recent.pk).update(created_at=boundary)
        self.owner_login()
        week = self.client.get('/admin-dashboard?period=7').context['analytics']
        self.assertEqual(week['charts'][0]['total'], 1)
        self.assertEqual(self.client.get('/admin-dashboard?period=today').context['analytics']['charts'][0]['total'], 0)
        self.assertEqual(self.client.get('/admin-dashboard?period=30').context['analytics']['charts'][0]['total'], 2)
        RetailOrder.objects.filter(pk=recent.pk).update(created_at=timezone.now() + timedelta(days=1))
        self.assertEqual(self.client.get('/admin-dashboard?period=all').context['analytics']['charts'][0]['total'], 1)

    def test_analytics_empty_period_shows_zero_without_fake_slices(self):
        self.owner_login()
        Prescription.objects.filter(pk=self.prescription.pk).update(created_at=timezone.now() - timedelta(days=40))
        response = self.client.get('/admin-dashboard')
        self.assertContains(response, 'No orders in this period.', count=2)
        self.assertContains(response, 'No uploads in this period.')
        self.assertNotContains(response, 'conic-gradient(')
        for chart in response.context['analytics']['charts']:
            self.assertEqual(chart['total'], 0)
            self.assertEqual(chart['segments'], [])

    def test_analytics_invalid_period_is_rejected(self):
        self.owner_login()
        response = self.client.get('/admin-dashboard?period=invalid')
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'Select a valid choice', status_code=400)
        self.assertIsNone(response.context['analytics'])

    def unused_prescription(self):
        return Prescription.objects.create(user=self.customer,
            prescription_file=SimpleUploadedFile('delete.png', b'deletable-upload', content_type='image/png'))

    def deletion_data(self, prescription):
        path = f'/admin-dashboard/prescriptions/{prescription.pk}/delete/'
        response = self.client.get(path)
        return {'version': response.context['form'].initial['version'], 'confirm': 'on'}

    def test_delete_requires_superuser_and_get_never_deletes(self):
        prescription = self.unused_prescription()
        path = f'/admin-dashboard/prescriptions/{prescription.pk}/delete/'
        self.assertEqual(self.client.get(path).status_code, 302)
        self.assertEqual(self.client.post(path, {'confirm': 'on'}).status_code, 302)
        force_customer_login(self.client, self.customer)
        self.assertEqual(self.client.get(path).status_code, 302)
        for user in [self.staff, self.customer]:
            force_admin_login(self.client, user)
            self.assertEqual(self.client.get(path).status_code, 403)
            self.assertEqual(self.client.post(path, {'confirm': 'on'}).status_code, 403)
        self.owner_login()
        self.assertContains(self.client.get(path), 'Delete permanently')
        self.assertTrue(Prescription.objects.filter(pk=prescription.pk).exists())
        self.assertTrue(prescription.prescription_file.storage.exists(prescription.prescription_file.name))

    def test_delete_removes_unused_record_values_notifications_and_upload_after_commit(self):
        prescription = self.unused_prescription()
        prescription_id = prescription.pk
        path = f'/admin-dashboard/prescriptions/{prescription_id}/delete/'
        storage, filename = prescription.prescription_file.storage, prescription.prescription_file.name
        PrescriptionEyeValue.objects.create(prescription=prescription, eye='right', sphere=Decimal('-1.25'))
        PrescriptionNotificationEvent.objects.create(prescription=prescription, event_type='submitted', channel='sms', recipient=self.customer.phone_number, deduplication_key=f'delete-{prescription.pk}')
        self.owner_login()
        data = self.deletion_data(prescription)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(path, data)
            self.assertTrue(storage.exists(filename))
        self.assertRedirects(response, '/admin-dashboard/prescriptions/', fetch_redirect_response=False)
        self.assertFalse(Prescription.objects.filter(pk=prescription_id).exists())
        self.assertFalse(PrescriptionEyeValue.objects.filter(prescription_id=prescription_id).exists())
        self.assertFalse(PrescriptionNotificationEvent.objects.filter(prescription_id=prescription_id).exists())
        self.assertFalse(storage.exists(filename))
        entry = LogEntry.objects.latest('pk')
        self.assertEqual(entry.action_flag, DELETION)
        self.assertTrue(json.loads(entry.change_message)['after']['file_removed'])
        self.assertNotIn('eye_values', entry.change_message)
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_delete_requires_confirmation_and_rejects_stale_review(self):
        prescription = self.unused_prescription()
        path = f'/admin-dashboard/prescriptions/{prescription.pk}/delete/'
        self.owner_login()
        data = self.deletion_data(prescription)
        self.assertEqual(self.client.post(path, {'version': data['version']}).status_code, 400)
        prescription.status = 'under_review'
        prescription.save()
        self.assertEqual(self.client.post(path, data).status_code, 409)
        self.assertTrue(Prescription.objects.filter(pk=prescription.pk).exists())

    def test_delete_preserves_prescription_and_file_when_order_link_is_added(self):
        self.owner_login()
        data = self.deletion_data(self.prescription)
        item = self.link_prescription_to_order()
        path = f'/admin-dashboard/prescriptions/{self.prescription.pk}/delete/'
        response = self.client.post(path, data)
        self.assertContains(response, 'linked to a cart or order', status_code=409)
        self.assertNotContains(self.client.get(path), 'Delete permanently')
        self.assertTrue(Prescription.objects.filter(pk=self.prescription.pk).exists())
        self.assertTrue(self.prescription.prescription_file.storage.exists(self.prescription.prescription_file.name))
        self.assertEqual(item.order.items.get(pk=item.pk).prescription_id, self.prescription.pk)
        self.assertFalse(LogEntry.objects.filter(action_flag=DELETION).exists())

    def test_delete_preserves_prescription_used_in_open_cart(self):
        self.offer.supports_powered_lenses = True
        self.offer.save()
        cart = get_or_create_open_retail_cart(user=self.customer)
        item = RetailCartItem.objects.create(cart=cart, item_type='powered_eyewear', offer=self.offer, quantity=1)
        PoweredEyewearConfiguration.objects.create(cart_item=item, prescription=self.prescription)
        self.owner_login()
        path = f'/admin-dashboard/prescriptions/{self.prescription.pk}/delete/'
        self.assertContains(self.client.get(path), 'linked to a cart or order')
        self.assertEqual(self.client.post(path, {'confirm': 'on'}).status_code, 409)
        self.assertTrue(Prescription.objects.filter(pk=self.prescription.pk).exists())
        self.assertTrue(RetailCartItem.objects.filter(pk=item.pk).exists())

    def test_delete_requires_admin_csrf_token(self):
        prescription = self.unused_prescription()
        path = f'/admin-dashboard/prescriptions/{prescription.pk}/delete/'
        client = Client(enforce_csrf_checks=True)
        self.owner_login(client)
        force_customer_login(client, self.customer)
        client.get('/backend/auth/csrf/')
        response = client.get(path)
        data = {'version': response.context['form'].initial['version'], 'confirm': 'on'}
        self.assertEqual(client.post(path, data).status_code, 403)
        self.assertEqual(client.post(path, data, HTTP_X_CSRFTOKEN=client.cookies[settings.CSRF_COOKIE_NAME].value).status_code, 403)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(client.post(path, data, HTTP_X_CSRFTOKEN=client.cookies[settings.ADMIN_CSRF_COOKIE_NAME].value).status_code, 302)

    def test_delete_reports_failed_file_cleanup_in_audit(self):
        prescription = self.unused_prescription()
        path = f'/admin-dashboard/prescriptions/{prescription.pk}/delete/'
        self.owner_login()
        data = self.deletion_data(prescription)
        with self.assertLogs('apps.dashboard.views', level='ERROR'):
            with patch.object(prescription.prescription_file.storage, 'delete', side_effect=OSError('Storage unavailable')):
                with self.captureOnCommitCallbacks(execute=True):
                    response = self.client.post(path, data)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Prescription.objects.filter(pk=prescription.pk).exists())
        self.assertFalse(json.loads(LogEntry.objects.latest('pk').change_message)['after']['file_removed'])
