"""One-time, operator-requested setup of editable retail lens packages."""
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.catalog.models import Colour, ProductDesign, ProductOffer, ProductVariant
from apps.lenses.models import LensCoating, LensPrescriptionRule, LensRefractiveIndex, LensSpecification, LensVisionType


# INR per pair, GST included. The frame is priced separately.
EXAMPLES = (
    ("SV-AG", True, "anti_glare", "Anti-glare single vision lenses", "SV", "499", "AG"),
    ("SV-BC", True, "blue_cut", "Blue ray cut single vision lenses", "SV", "799", "BC"),
    ("ZP-AG", False, "anti_glare", "Zero-power anti-glare lenses", "SV", "399", "AG"),
    ("ZP-BC", False, "blue_cut", "Zero-power blue cut lenses", "SV", "599", "BC"),
    ("BF-D", True, "bifocal_d", "Regular Bifocal D lenses", "BF", "999", ""),
    ("BF-KT", True, "bifocal_kt", "Circular Bifocal KT lenses", "BF", "1199", ""),
    ("PG-AG", True, "progressive_anti_glare", "Anti-glare progressive lenses", "PROG", "1999", "AG"),
    ("PG-BC", True, "progressive_blue_cut", "Blue ray cut progressive lenses", "PROG", "2499", "BC"),
)


class Command(BaseCommand):
    help = "Configure missing lens packages with example prices. Defaults to a read-only plan; existing packages and prices are preserved."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Create missing packages using the listed example prices.")
        parser.add_argument("--enable-frames", action="store_true", help="Enable fitted lenses on active store frame-only offers.")

    @transaction.atomic
    def handle(self, **options):
        apply = options["apply"]
        self.stdout.write("Example lens setup: " + ("APPLY" if apply else "PLAN ONLY"))
        self.stdout.write(f"Existing lens specifications: {LensSpecification.objects.count()}")
        created_count = 0
        for code, powered, package_type, name, vision_code, price, coating_code in EXAMPLES:
            existing = LensSpecification.objects.filter(package_type=package_type, is_powered=powered).select_related("offer").first()
            if existing:
                self.stdout.write(f"Keep existing {code}: {existing.offer.sku}, INR {existing.offer.selling_price_including_gst}")
                continue
            self.stdout.write(f"{'Create' if apply else 'Would create'} {code}: {name}, INR {price}/pair including GST")
            if not apply:
                continue
            gst_rate = ProductOffer.objects.filter(offer_type=ProductOffer.OfferType.LENS, is_active=True).values_list("gst_rate", flat=True).first()
            if gst_rate is None:
                gst_rate = ProductOffer.objects.filter(offer_type=ProductOffer.OfferType.FRAME_ONLY, is_active=True).values_list("gst_rate", flat=True).first()
            if gst_rate is None:
                raise CommandError("Configure a store GST rate on a frame or lens offer before setting up example packages.")
            # Dedicated setup identifiers avoid altering unrelated catalogue entries.
            colour, _ = Colour.objects.get_or_create(name="Lens package clear")
            index, _ = LensRefractiveIndex.objects.get_or_create(value=Decimal("1.50"), defaults={"display_name": "Standard"})
            vision_name = {"SV": "Single vision package", "BF": "Bifocal package", "PROG": "Progressive package"}[vision_code]
            vision, _ = LensVisionType.objects.get_or_create(code=f"CA_{vision_code}", defaults={"name": vision_name})
            design, _ = ProductDesign.objects.get_or_create(
                kind=ProductDesign.Kind.LENS, supplier_model_number=f"CA-EXAMPLE-{code}",
                defaults={"name": name, "status": ProductDesign.Status.ACTIVE,
                          "description": "Example lens package with editable GST-inclusive pricing. Update its price and prescription rules in Admin as needed."},
            )
            variant, _ = ProductVariant.objects.get_or_create(
                design=design, colour=colour,
                defaults={"stock_mode": ProductVariant.StockMode.STATUS_ONLY, "manual_stock_status": ProductVariant.StockStatus.AVAILABLE},
            )
            offer, _ = ProductOffer.objects.get_or_create(
                variant=variant, offer_type=ProductOffer.OfferType.LENS,
                defaults={"requires_prescription": powered, "status": ProductOffer.Status.AVAILABLE,
                          "mrp_including_gst": Decimal(price), "selling_price_including_gst": Decimal(price), "gst_rate": gst_rate},
            )
            lens, lens_created = LensSpecification.objects.get_or_create(
                offer=offer,
                defaults={"vision_type": vision, "refractive_index": index, "is_powered": powered,
                          "package_type": package_type, "selling_unit": LensSpecification.SellingUnit.PAIR},
            )
            # Only initialize new specifications. Re-running must preserve owner edits.
            if not lens_created:
                self.stdout.write(f"Preserved existing specification {offer.sku}; assign its package type in Admin if needed.")
                continue
            if coating_code:
                coating, _ = LensCoating.objects.get_or_create(
                    code=f"CA_{coating_code}", defaults={"name": "Anti-glare" if coating_code == "AG" else "Blue-light filtering"},
                )
                lens.coatings.add(coating)
            if powered:
                LensPrescriptionRule.objects.create(
                    lens=lens, name="Example package range — editable after optical review",
                    minimum_sphere=Decimal("-6"), maximum_sphere=Decimal("6"),
                    # No cylinder bound is imposed when the approved prescription
                    # omits CYL. The optical team still reviews every prescription.
                    **({"minimum_add_power": Decimal("0.25"), "maximum_add_power": Decimal("4")} if vision_code != "SV" else {}),
                )
            created_count += 1
        if options["enable_frames"]:
            frames = ProductOffer.objects.filter(
                offer_type=ProductOffer.OfferType.FRAME_ONLY, is_active=True, variant__is_active=True,
                variant__design__kind=ProductDesign.Kind.FRAME, variant__design__status=ProductDesign.Status.ACTIVE,
                supports_powered_lenses=False,
            )
            count = frames.count()
            if apply:
                frames.update(supports_powered_lenses=True)
            self.stdout.write(f"{'Enabled' if apply else 'Would enable'} fitted lenses on {count} frame offers.")
        if apply:
            self.stdout.write(self.style.SUCCESS(f"Created {created_count} lens packages. Existing prices and catalogue records preserved."))
