from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.retail_orders.razorpay_gateway import RazorpayGateway, RazorpayGatewayError


class Command(BaseCommand):
    help = "Check Razorpay settings; optionally verify API authentication using a read-only request."

    def add_arguments(self, parser):
        parser.add_argument("--verify-auth", action="store_true", help="Read one order page; never create a payment or order.")

    def handle(self, **options):
        missing = [name for name in ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"]
                   if not str(getattr(settings, name, "") or "").strip()]
        if options["verify_auth"]:
            if any(name in missing for name in ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"]):
                raise CommandError("Configure the Razorpay key ID and key secret before verifying authentication.")
            gateway = RazorpayGateway()
            if gateway.base_url != "https://api.razorpay.com/v1":
                raise CommandError("Live credential verification requires the official Razorpay API URL.")
            try:
                gateway._request(method="GET", path="orders?count=1")
            except RazorpayGatewayError as exc:
                raise CommandError(f"Razorpay API authentication check failed: {exc.code} (HTTP {exc.status_code or 'unavailable'}).") from None
            self.stdout.write(self.style.SUCCESS("Razorpay API authentication succeeded. No orders or payments were created."))
        if missing:
            raise CommandError("Missing settings: " + ", ".join(missing))
        self.stdout.write(self.style.SUCCESS("Razorpay credentials and webhook secret are configured. Verify provider webhook delivery before launch."))
