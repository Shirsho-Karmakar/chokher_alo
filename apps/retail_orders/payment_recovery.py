"""Reconcile unsuccessful checkouts using authenticated, read-only gateway data."""
from django.utils import timezone

from .models import RetailOrder, RetailPaymentAttempt
from .razorpay_gateway import RazorpayGateway, RazorpayGatewayError, amount_to_subunits
from .services import RetailCheckoutError, confirm_online_payment, fail_online_payment


def end_online_checkout(*, payment_attempt, reason="dismissed", gateway=None):
    attempt = RetailPaymentAttempt.objects.select_related("order").get(pk=payment_attempt.pk)
    order = attempt.order
    if attempt.payment_method != RetailOrder.PaymentMethod.RAZORPAY:
        raise RetailCheckoutError("invalid_payment_method", "This is not an online payment.")
    if order.payment_status in {RetailOrder.PaymentStatus.PAID, RetailOrder.PaymentStatus.REFUND_PENDING, RetailOrder.PaymentStatus.REFUNDED}:
        return order
    if order.status in {RetailOrder.Status.PAYMENT_FAILED, RetailOrder.Status.CANCELLED}:
        return order

    payments = []
    if attempt.provider_order_id:
        payload = (gateway or RazorpayGateway()).fetch_order_payments(attempt.provider_order_id)
        payments = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(payments, list) or payload.get("count") != len(payments):
            raise RazorpayGatewayError("razorpay_invalid_response", "Could not verify the payment status. Check the order before trying again.")
        for payment in payments:
            if (not isinstance(payment, dict) or not payment.get("id")
                    or payment.get("order_id") != attempt.provider_order_id
                    or payment.get("amount") != amount_to_subunits(attempt.amount_including_gst)
                    or payment.get("currency") != attempt.currency
                    or payment.get("status") not in {"created", "authorized", "captured", "refunded", "failed"}):
                raise RetailCheckoutError("payment_details_mismatch", "The provider payment did not match this order.")
        captured = next((payment for payment in payments if payment["status"] == "captured"), None)
        if captured:
            return confirm_online_payment(payment_attempt=attempt, provider_payment_id=captured["id"],
                                          provider_signature="", signature_verified=True, response_payload=captured)
        if any(payment["status"] in {"authorized", "refunded"} for payment in payments):
            raise RetailCheckoutError("payment_processing", "Your bank is still confirming this payment. Check this order's status before paying again. You can continue shopping separately.")

    return fail_online_payment(payment_attempt=attempt, response_payload={
        "source": "checkout_ended", "reason": reason,
        "provider_payment_statuses": [{"id": payment["id"], "status": payment["status"]} for payment in payments],
    })


def overdue_online_attempts(*, user=None):
    attempts = RetailPaymentAttempt.objects.filter(
        payment_method=RetailOrder.PaymentMethod.RAZORPAY,
        status__in=[RetailPaymentAttempt.Status.CREATED, RetailPaymentAttempt.Status.PENDING, RetailPaymentAttempt.Status.AUTHORIZED],
        order__status=RetailOrder.Status.AWAITING_PAYMENT,
        order__payment_status=RetailOrder.PaymentStatus.PENDING,
        expires_at__lte=timezone.now(),
    ).select_related("order").order_by("created_at")
    return attempts.filter(order__user=user) if user else attempts
