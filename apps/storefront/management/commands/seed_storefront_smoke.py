from decimal import Decimal

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.catalog.models import Colour, ProductDesign, ProductImage, ProductOffer, ProductVariant
from apps.locations.models import Address, ServiceablePincode
from apps.lenses.models import LensSpecification, LensVisionType, LensRefractiveIndex, LensPrescriptionRule
from apps.retail_orders.models import RetailCheckoutPolicy
from apps.wholesale.models import WholesaleAccount


class Command(BaseCommand):
    help = "Seed the isolated browser-test database (config.settings.smoke only)."

    def add_arguments(self, parser):
        parser.add_argument("--with-admin", action="store_true", help="Create the isolated browser suite's test administrator.")

    def handle(self, **options):
        if not getattr(settings, "STOREFRONT_SMOKE_TESTS", False):
            raise CommandError("This command requires --settings=config.settings.smoke.")
        colour, _ = Colour.objects.get_or_create(name="Migration Black")
        for name in ["Migration Classic Frame", "Migration Round Frame"]:
            design, _ = ProductDesign.objects.get_or_create(
                name=name, defaults={"kind": "frame", "status": "active", "description": "Migration browser test product."},
            )
            variant, _ = ProductVariant.objects.get_or_create(design=design, colour=colour, defaults={"stock_quantity": 100, "stock_mode": "quantity"})
            frame, _ = ProductOffer.objects.get_or_create(variant=variant, offer_type="frame_only", defaults={
                "status": "available", "mrp_including_gst": Decimal("2000"),
                "selling_price_including_gst": Decimal("1500"), "gst_rate": Decimal("18"),
            })
            if not frame.supports_powered_lenses:
                frame.supports_powered_lenses = True
                frame.save(update_fields=["supports_powered_lenses"])
            if not variant.images.exists():
                with (settings.BASE_DIR / "frontend/public/products/frame-13.png").open("rb") as photo:
                    ProductImage.objects.create(variant=variant, image=File(photo, name="frame.png"), is_primary=True)
        clear, _ = Colour.objects.get_or_create(name="Migration Clear")
        index, _ = LensRefractiveIndex.objects.get_or_create(value=Decimal("1.50"))
        for powered in (True, False):
            package_types = LensSpecification.PackageType.choices if powered else LensSpecification.PackageType.choices[:2]
            for package_type, label in package_types:
                code = "BF" if package_type.startswith("bifocal") else "PROG" if package_type.startswith("progressive") else "SV"
                vision, _ = LensVisionType.objects.get_or_create(code=code, defaults={"name": {"SV": "Single vision", "BF": "Bifocal", "PROG": "Progressive"}[code]})
                design, _ = ProductDesign.objects.get_or_create(name=f"Migration {'Power' if powered else 'Zero'} {label}", defaults={"kind": "lens", "status": "active"})
                variant, _ = ProductVariant.objects.get_or_create(design=design, colour=clear, defaults={"stock_mode": "status_only", "manual_stock_status": "available"})
                offer, _ = ProductOffer.objects.get_or_create(variant=variant, offer_type="lens", defaults={"status": "available", "requires_prescription": powered, "mrp_including_gst": Decimal("1000"), "selling_price_including_gst": Decimal("500"), "gst_rate": Decimal("18")})
                lens, _ = LensSpecification.objects.get_or_create(offer=offer, defaults={"vision_type": vision, "refractive_index": index, "is_powered": powered, "package_type": package_type})
                if powered:
                    LensPrescriptionRule.objects.get_or_create(lens=lens, name="Migration supported powers", defaults={"minimum_sphere": Decimal("-10"), "maximum_sphere": Decimal("10"), **({"minimum_add_power": Decimal("0.25"), "maximum_add_power": Decimal("4")} if code != "SV" else {})})
        ServiceablePincode.objects.get_or_create(postal_code="700001", defaults={
            "state": "WB", "city": "Kolkata", "district": "Kolkata", "status": "active",
        })
        RetailCheckoutPolicy.objects.get_or_create(name="Migration test", defaults={
            "is_active": True, "cod_enabled": True, "free_delivery_threshold_including_gst": Decimal("5000"),
        })
        for phone, trade in [("+919876543211", False), ("+919876543212", True)]:
            user, _ = User.objects.get_or_create(username=phone, defaults={"phone_number": phone, "phone_verified": True})
            if (user.first_name, user.last_name) != ("Test", "Customer"):
                user.first_name, user.last_name = "Test", "Customer"
                user.save(update_fields=["first_name", "last_name"])
            Address.objects.get_or_create(user=user, label="Test", defaults={
                "recipient_name": "Migration Customer", "phone_number": phone, "address_line_1": "1 Test Street",
                "city": "Kolkata", "district": "Kolkata", "state": "WB", "postal_code": "700001",
                "is_default_delivery": True, "is_default_billing": True,
            })
            if trade:
                WholesaleAccount.objects.get_or_create(user=user, defaults={
                    "status": "approved", "business_name": "Migration Optics", "contact_person_name": "Migration",
                    "invoice_email": "migration@example.com",
                })
        if options["with_admin"]:
            administrator, _ = User.objects.get_or_create(username="browser-test-admin")
            administrator.is_staff = True
            administrator.is_superuser = True
            administrator.set_password("browser-test-password")
            administrator.save()
        self.stdout.write(self.style.SUCCESS("Isolated browser fixtures ready."))
