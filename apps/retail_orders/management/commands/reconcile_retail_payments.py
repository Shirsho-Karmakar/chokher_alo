from django.core.management.base import BaseCommand

from apps.retail_orders.models import RetailOrder
from apps.retail_orders.payment_recovery import end_online_checkout, overdue_online_attempts
from apps.retail_orders.razorpay_gateway import RazorpayGatewayError
from apps.retail_orders.services import RetailCheckoutError


class Command(BaseCommand):
    help = "Verify overdue online payments with Razorpay, fail unpaid attempts, and release their carts. Defaults to a read-only plan."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, **options):
        attempts = list(overdue_online_attempts())
        self.stdout.write(f"Overdue awaiting-payment attempts: {len(attempts)}")
        if not options["apply"]:
            self.stdout.write("Plan only. Use --apply to verify each attempt with Razorpay and reconcile it.")
            return
        failed = paid = review = skipped = 0
        for attempt in attempts:
            try:
                order = end_online_checkout(payment_attempt=attempt, reason="expired_checkout")
                if order.payment_status == RetailOrder.PaymentStatus.PAID:
                    paid += 1
                elif order.payment_status == RetailOrder.PaymentStatus.REFUND_PENDING:
                    review += 1
                elif order.payment_status == RetailOrder.PaymentStatus.FAILED:
                    failed += 1
                else:
                    skipped += 1
            except (RazorpayGatewayError, RetailCheckoutError) as exc:
                skipped += 1
                self.stdout.write(f"Preserved an attempt for review: {exc.code}")
        self.stdout.write(f"Payment reconciliation: {failed} failed, {paid} paid, {review} refund review, {skipped} preserved for later verification.")
