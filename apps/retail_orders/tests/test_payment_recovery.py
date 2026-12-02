from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Colour, ProductDesign, ProductOffer, ProductVariant
from apps.locations.models import Address, ServiceablePincode
from apps.retail_cart.models import RetailCart
from apps.retail_cart.services import add_standard_offer, get_or_create_open_retail_cart
from apps.retail_orders.models import RetailCheckoutPolicy, RetailOrder, RetailPaymentAttempt, RetailStockReservation
from apps.retail_orders.payment_recovery import end_online_checkout
from apps.retail_orders.razorpay_gateway import RazorpayGatewayError, amount_to_subunits
from apps.retail_orders.services import confirm_online_payment, create_retail_checkout, fail_online_payment


class PaymentRecoveryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="recovery-shopper", phone_number="+919876543219", phone_verified=True)
        self.client.force_login(self.user)
        RetailCheckoutPolicy.objects.create(name="Recovery policy", is_active=True, cod_enabled=True, free_delivery_threshold_including_gst="5000")
        ServiceablePincode.objects.create(postal_code="700001", state="WB", city="Kolkata", district="Kolkata", status="active")
        self.address = Address.objects.create(user=self.user, label="Home", recipient_name="Recovery Test", phone_number="+919876543219", address_line_1="1 Test Road", city="Kolkata", district="Kolkata", state="WB", postal_code="700001")
        colour = Colour.objects.create(name="Recovery black")
        design = ProductDesign.objects.create(name="Recovery frame", kind="frame", status="active")
        self.variant = ProductVariant.objects.create(design=design, colour=colour, stock_mode="quantity", stock_quantity=20)
        self.offer = ProductOffer.objects.create(variant=self.variant, offer_type="frame_only", status="available", selling_price_including_gst="1000", mrp_including_gst="1500", gst_rate="18")

    def checkout(self, cart=None, method="razorpay"):
        if cart is None:
            cart = get_or_create_open_retail_cart(user=self.user)
            add_standard_offer(cart=cart, offer=self.offer, quantity=1)
        result = create_retail_checkout(cart=cart, fulfillment_method="delivery", payment_method=method, shipping_address=self.address)
        if method == "razorpay":
            result.payment_attempt.provider_order_id = f"order_recovery_{result.order.pk}"
            result.payment_attempt.save()
        return result

    def payment(self, result, status="failed", **overrides):
        return {"id": f"pay_recovery_{result.order.pk}", "order_id": result.payment_attempt.provider_order_id,
                "amount": amount_to_subunits(result.order.grand_total_including_gst), "currency": "INR", "status": status, **overrides}

    def end(self, result, payments=None):
        if payments is None:
            payments = [self.payment(result)]
        with patch("apps.retail_orders.razorpay_gateway.RazorpayGateway.fetch_order_payments", return_value={"items": payments, "count": len(payments)}):
            return self.client.post(reverse("retail_orders:payment_ended", args=[result.order.order_number]), {"reason": "failed"})

    def test_failure_is_terminal_releases_stock_and_allows_fresh_order(self):
        first = self.checkout()
        response = self.end(first)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["order"]["status"], "payment_failed")
        self.assertEqual(response.json()["order"]["payment_status"], "failed")
        first.payment_attempt.refresh_from_db()
        self.assertEqual(first.payment_attempt.status, "failed")
        self.assertEqual(first.order.stock_reservations.get().status, "released")
        cart = get_or_create_open_retail_cart(user=self.user)
        self.assertEqual(cart.pk, first.order.source_cart_id)
        second = self.checkout(cart=cart)
        self.assertNotEqual(second.order.order_number, first.order.order_number)
        self.assertNotEqual(second.payment_attempt.provider_order_id, first.payment_attempt.provider_order_id)

    def test_unfinished_checkout_never_blocks_an_independent_bag_or_cod_order(self):
        first = self.checkout()
        new_cart = get_or_create_open_retail_cart(user=self.user)
        self.assertNotEqual(new_cart.pk, first.order.source_cart_id)
        add_standard_offer(cart=new_cart, offer=self.offer, quantity=1)
        second = self.checkout(cart=new_cart, method="cod")
        self.assertEqual(second.order.status, "confirmed")
        self.assertEqual(self.end(first).status_code, 200)
        second.order.source_cart.refresh_from_db()
        self.assertEqual(second.order.source_cart.status, "converted")
        first.order.source_cart.refresh_from_db()
        self.assertEqual(first.order.source_cart.status, "open")

    def test_failure_preserves_a_new_open_bag(self):
        first = self.checkout()
        new_cart = get_or_create_open_retail_cart(user=self.user)
        add_standard_offer(cart=new_cart, offer=self.offer, quantity=3)
        self.assertEqual(self.end(first).status_code, 200)
        first.order.source_cart.refresh_from_db()
        self.assertEqual(first.order.source_cart.status, "abandoned")
        self.assertEqual(get_or_create_open_retail_cart(user=self.user).pk, new_cart.pk)
        self.assertEqual(new_cart.items.get().quantity, 3)

    def test_duplicate_failure_is_idempotent(self):
        first = self.checkout()
        self.assertEqual(self.end(first).status_code, 200)
        self.assertEqual(self.end(first).status_code, 200)
        self.assertEqual(first.order.status_history.filter(new_status="payment_failed").count(), 1)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 20)

    def test_another_customer_cannot_fail_an_order(self):
        first = self.checkout()
        other = get_user_model().objects.create_user(username="different-shopper")
        self.client.force_login(other)
        with patch("apps.retail_orders.razorpay_gateway.RazorpayGateway.fetch_order_payments") as fetched:
            self.assertEqual(self.end(first).status_code, 404)
            fetched.assert_not_called()

    def test_captured_payment_is_confirmed_instead_of_failed(self):
        first = self.checkout()
        response = self.end(first, [self.payment(first, "captured")])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["order"]["payment_status"], "paid")
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 19)
        with patch("apps.retail_orders.razorpay_gateway.RazorpayGateway.fetch_order_payments") as fetched:
            self.assertEqual(self.end(first).json()["order"]["payment_status"], "paid")
            fetched.assert_not_called()

    def test_authorized_payment_is_preserved_without_blocking_other_orders(self):
        first = self.checkout()
        response = self.end(first, [self.payment(first, "authorized")])
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json()["error"]["code"], "payment_processing")
        first.order.refresh_from_db()
        self.assertEqual(first.order.payment_status, "pending")
        self.assertNotEqual(get_or_create_open_retail_cart(user=self.user).pk, first.order.source_cart_id)

    def test_closing_an_unpaid_created_payment_finalizes_failure(self):
        first = self.checkout()
        response = self.end(first, [self.payment(first, "created")])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["order"]["payment_status"], "failed")

    def test_provider_mismatch_cannot_finalize_payment(self):
        first = self.checkout()
        response = self.end(first, [self.payment(first, amount=1)])
        self.assertEqual(response.status_code, 400, response.content)
        first.order.refresh_from_db()
        self.assertEqual(first.order.payment_status, "pending")

    def test_gateway_outage_preserves_order_and_customer_can_still_shop(self):
        first = self.checkout()
        gateway = Mock()
        gateway.fetch_order_payments.side_effect = RazorpayGatewayError("razorpay_connection_error", "Gateway unavailable")
        with self.assertRaises(RazorpayGatewayError):
            end_online_checkout(payment_attempt=first.payment_attempt, gateway=gateway)
        first.order.refresh_from_db()
        self.assertEqual(first.order.status, "awaiting_payment")
        self.assertNotEqual(get_or_create_open_retail_cart(user=self.user).pk, first.order.source_cart_id)

    def test_late_capture_does_not_resurrect_failed_order_or_touch_new_checkout(self):
        first = self.checkout()
        self.assertEqual(self.end(first).status_code, 200)
        cart = get_or_create_open_retail_cart(user=self.user)
        second = self.checkout(cart=cart)
        confirm_online_payment(payment_attempt=first.payment_attempt, provider_payment_id="pay_late", provider_signature="verified", signature_verified=True)
        first.order.refresh_from_db()
        second.order.refresh_from_db()
        cart.refresh_from_db()
        self.variant.refresh_from_db()
        self.assertEqual((first.order.status, first.order.payment_status), ("payment_failed", "refund_pending"))
        self.assertEqual((second.order.status, second.order.payment_status), ("awaiting_payment", "pending"))
        self.assertEqual(cart.status, "checkout_started")
        self.assertEqual(self.variant.stock_quantity, 20)
        self.assertEqual(second.order.stock_reservations.get().status, "active")
        first.payment_attempt.refresh_from_db()
        self.assertEqual(first.payment_attempt.response_payload["reconciliation"]["source"], "late_payment_capture")

    def test_late_failure_never_reopens_a_new_checkout(self):
        first = self.checkout()
        self.assertEqual(self.end(first).status_code, 200)
        cart = get_or_create_open_retail_cart(user=self.user)
        second = self.checkout(cart=cart)
        fail_online_payment(payment_attempt=first.payment_attempt)
        cart.refresh_from_db()
        self.assertEqual(cart.status, "checkout_started")
        second.order.refresh_from_db()
        self.assertEqual(second.order.payment_status, "pending")

    def test_reconciliation_command_verifies_overdue_attempts_and_preserves_active_ones(self):
        first = self.checkout()
        first.payment_attempt.expires_at = timezone.now() - timedelta(minutes=1)
        first.payment_attempt.save()
        active = self.checkout()
        output = StringIO()
        with patch("apps.retail_orders.razorpay_gateway.RazorpayGateway.fetch_order_payments", return_value={"items": [], "count": 0}) as fetched:
            call_command("reconcile_retail_payments", apply=True, stdout=output)
        first.order.refresh_from_db()
        active.order.refresh_from_db()
        self.assertEqual(first.order.status, "payment_failed")
        self.assertEqual(active.order.status, "awaiting_payment")
        fetched.assert_called_once_with(first.payment_attempt.provider_order_id)
        self.assertIn("1 failed", output.getvalue())

    def test_all_awaiting_cleanup_includes_unexpired_and_legacy_failed_attempts(self):
        current = self.checkout()
        legacy = self.checkout()
        legacy.payment_attempt.status = RetailPaymentAttempt.Status.FAILED
        legacy.payment_attempt.save()
        output = StringIO()
        with patch("apps.retail_orders.razorpay_gateway.RazorpayGateway.fetch_order_payments", return_value={"items": [], "count": 0}) as fetched:
            call_command("reconcile_retail_payments", all_awaiting=True, apply=True, stdout=output)
        self.assertEqual(fetched.call_count, 2)
        for result in (current, legacy):
            result.order.refresh_from_db()
            self.assertEqual((result.order.status, result.order.payment_status), ("payment_failed", "failed"))
            self.assertEqual(result.order.stock_reservations.get().status, "released")
        self.assertIn("Awaiting-payment orders after reconciliation: 0", output.getvalue())

    def test_all_awaiting_plan_never_modifies_data_or_contacts_gateway(self):
        current = self.checkout()
        output = StringIO()
        with patch("apps.retail_orders.razorpay_gateway.RazorpayGateway.fetch_order_payments") as fetched:
            call_command("reconcile_retail_payments", all_awaiting=True, stdout=output)
        fetched.assert_not_called()
        current.order.refresh_from_db()
        self.assertEqual(current.order.status, "awaiting_payment")
        self.assertIn("All awaiting-payment attempts: 1", output.getvalue())

    def test_all_awaiting_cleanup_preserves_authorized_or_unverifiable_payments(self):
        current = self.checkout()
        output = StringIO()
        with patch("apps.retail_orders.razorpay_gateway.RazorpayGateway.fetch_order_payments", return_value={"items": [self.payment(current, "authorized")], "count": 1}):
            call_command("reconcile_retail_payments", all_awaiting=True, apply=True, stdout=output)
        current.order.refresh_from_db()
        self.assertEqual(current.order.status, "awaiting_payment")
        self.assertIn("1 preserved", output.getvalue())
        self.assertIn("Awaiting-payment orders after reconciliation: 1", output.getvalue())
