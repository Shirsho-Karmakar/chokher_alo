from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.catalog.models import Colour, ProductDesign, ProductOffer, ProductVariant
from apps.lenses.management.commands.configure_example_lenses import EXAMPLES
from apps.lenses.models import LensSpecification


class ExampleLensSetupTests(TestCase):
    def setUp(self):
        colour = Colour.objects.create(name="Setup black")
        design = ProductDesign.objects.create(name="Setup frame", kind="frame", status="active")
        variant = ProductVariant.objects.create(design=design, colour=colour, stock_mode="quantity", stock_quantity=10)
        self.frame = ProductOffer.objects.create(variant=variant, offer_type="frame_only", status="available", mrp_including_gst="1500", selling_price_including_gst="1000", gst_rate="12")

    def run_setup(self, **options):
        call_command("configure_example_lenses", stdout=StringIO(), **options)

    def test_plan_does_not_write(self):
        self.run_setup(enable_frames=True)
        self.assertEqual(ProductOffer.objects.count(), 1)
        self.assertFalse(LensSpecification.objects.exists())
        self.frame.refresh_from_db()
        self.assertFalse(self.frame.supports_powered_lenses)

    def test_all_eight_packages_use_example_prices_and_existing_store_tax_rate(self):
        self.run_setup(apply=True, enable_frames=True)
        self.assertEqual(LensSpecification.objects.count(), 8)
        self.frame.refresh_from_db()
        self.assertTrue(self.frame.supports_powered_lenses)
        response = self.client.get(reverse("lenses:packages"), {"sku": self.frame.sku})
        self.assertEqual(response.status_code, 200)
        packages = response.json()["packages"]
        self.assertEqual(len(packages), 8)
        for _, powered, package_type, _, _, price, _ in EXAMPLES:
            family = "zero" if not powered else "power" if package_type in {"anti_glare", "blue_cut"} else "multifocal"
            package = next(item for item in packages if item["family"] == family and item["package_type"] == package_type)
            self.assertEqual(Decimal(package["price_including_gst"]), Decimal(price))
        self.assertEqual(set(ProductOffer.objects.filter(offer_type="lens").values_list("gst_rate", flat=True)), {Decimal("12")})

    def test_rerunning_preserves_edited_prices_stock_and_disabled_packages(self):
        self.run_setup(apply=True, enable_frames=True)
        lens = LensSpecification.objects.get(package_type="blue_cut", is_powered=True)
        offer = lens.offer
        offer.selling_price_including_gst = Decimal("700")
        offer.status = "sold_out"
        offer.save()
        lens.is_active = False
        lens.save()
        self.run_setup(apply=True, enable_frames=True)
        self.assertEqual(LensSpecification.objects.count(), 8)
        offer.refresh_from_db()
        lens.refresh_from_db()
        self.assertEqual(offer.selling_price_including_gst, Decimal("700"))
        self.assertEqual(offer.status, "sold_out")
        self.assertFalse(lens.is_active)
