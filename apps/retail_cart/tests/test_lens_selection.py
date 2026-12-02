from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from apps.catalog.models import Colour, ProductDesign, ProductOffer, ProductVariant
from apps.lenses.models import LensCoating, LensPriceRule, LensPrescriptionRule, LensRefractiveIndex, LensSpecification, LensVisionType
from apps.locations.models import Address, ServiceablePincode
from apps.prescriptions.models import Prescription
from apps.retail_cart.models import RetailCartItem
from apps.retail_orders.models import RetailCheckoutPolicy


class LensSelectionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="lens-shopper", phone_number="+919876543219", phone_verified=True)
        self.client.force_login(self.user)
        self.colour = Colour.objects.create(name="Lens flow black")
        self.vision = LensVisionType.objects.create(code="SV", name="Single vision")
        self.index = LensRefractiveIndex.objects.create(value=Decimal("1.50"))
        self.frame = self.offer("Flow frame", "frame", "frame_only", "1000", supports_powered_lenses=True)
        self.power = self.lens("Power anti-glare", True)
        self.zero = self.lens("Zero anti-glare", False)

    def offer(self, name, kind, offer_type, price, **kwargs):
        design = ProductDesign.objects.create(name=name, kind=kind, status="active")
        variant = ProductVariant.objects.create(design=design, colour=self.colour, stock_mode="quantity", stock_quantity=20)
        return ProductOffer.objects.create(variant=variant, offer_type=offer_type, status="available", mrp_including_gst=price, selling_price_including_gst=price, gst_rate="18", **kwargs)

    def lens(self, name, powered):
        offer = self.offer(name, "lens", "lens", "500", requires_prescription=powered)
        lens = LensSpecification.objects.create(offer=offer, vision_type=self.vision, refractive_index=self.index, is_powered=powered, package_type="anti_glare")
        if powered:
            LensPrescriptionRule.objects.create(lens=lens, name="Supported", minimum_sphere="-5", maximum_sphere="5")
        return lens

    def manual(self, **values):
        data = {"right-sphere": "-1.25", "left-sphere": "-0.75", **values}
        response = self.client.post(reverse("prescriptions:manual"), data)
        self.assertEqual(response.status_code, 201, response.content)
        return Prescription.objects.get(pk=response.json()["prescription"]["id"])

    def add(self, lens=None, prescription=None, key=None):
        data = {"sku": self.frame.sku, "lens_id": (lens or self.zero).pk, "selection_key": str(key or uuid4())}
        if prescription:
            data["prescription_id"] = prescription.pk
        return self.client.post(reverse("retail_cart:add_lensed"), data)

    def checkout(self):
        ServiceablePincode.objects.create(postal_code="700001", state="WB", city="Kolkata", district="Kolkata", status="active")
        RetailCheckoutPolicy.objects.create(name="Lens checkout", is_active=True, cod_enabled=True, free_delivery_threshold_including_gst="5000")
        address = Address.objects.create(user=self.user, label="Home", recipient_name="Test", phone_number="+919876543219", address_line_1="1 Test Road", city="Kolkata", district="Kolkata", state="WB", postal_code="700001")
        return self.client.post(reverse("retail_orders:checkout_create"), {"fulfillment_method": "delivery", "payment_method": "cod", "shipping_address_id": address.pk, "billing_same_as_shipping": "true"})

    def test_manual_powers_need_no_file_and_are_sent_for_review(self):
        prescription = self.manual(**{"right-cylinder": "-0.50", "right-axis": "90"})
        self.assertEqual(prescription.source, "manual")
        self.assertFalse(prescription.prescription_file)
        self.assertEqual(prescription.status, "pending")
        self.assertEqual(prescription.eye_values.count(), 2)
        response = self.client.get(reverse("prescriptions:detail", args=[prescription.pk]))
        self.assertIsNone(response.json()["prescription"]["file_download_url"])

    def test_manual_validates_both_eyes_axis_and_multifocal_add(self):
        for data in [{"right-sphere": "-1"}, {"right-sphere": "-1", "left-sphere": "0", "right-cylinder": "-0.5"}, {"right-sphere": "-1", "left-sphere": "0", "lens_type": "multifocal"}, {"right-sphere": "-1", "left-sphere": "0", "lens_type": "multifocal", "right-add_power": "-1", "left-add_power": "2"}]:
            response = self.client.post(reverse("prescriptions:manual"), data)
            self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(Prescription.objects.exists())

    def test_manual_sphere_only_supports_lenses_with_zero_cylinder_ranges(self):
        rule = self.power.prescription_rules.get()
        rule.minimum_cylinder = rule.maximum_cylinder = Decimal("0")
        rule.save()
        prescription = self.manual()
        self.assertEqual(prescription.eye_values.get(eye="right").cylinder, Decimal("0"))
        prescription.status = "approved"
        prescription.save()
        response = self.add(self.power, prescription)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(response.json()["cart"]["validation"]["checkout_ready"])

    def test_multifocal_requires_add_power_in_approved_prescription(self):
        self.power.package_type = "bifocal_d"
        self.power.save()
        prescription = self.manual()
        prescription.status = "approved"
        prescription.save()
        response = self.add(self.power, prescription)
        self.assertEqual(response.status_code, 409, response.content)
        self.assertFalse(RetailCartItem.objects.exists())
        for eye in prescription.eye_values.all():
            eye.add_power = Decimal("2")
            eye.save()
        response = self.add(self.power, prescription)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(response.json()["cart"]["validation"]["checkout_ready"])

    def test_upload_keeps_file_and_leaves_transcription_to_team(self):
        response = self.client.post(reverse("prescriptions:upload"), {"prescription_file": SimpleUploadedFile("power.pdf", b"%PDF-1.4 test", content_type="application/pdf")})
        self.assertEqual(response.status_code, 201, response.content)
        prescription = Prescription.objects.get()
        self.assertEqual(prescription.source, "upload")
        self.assertFalse(prescription.eye_values.exists())
        added = self.add(self.power, prescription)
        self.assertEqual(added.status_code, 201, added.content)
        self.assertFalse(added.json()["cart"]["validation"]["checkout_ready"])

    def test_packages_use_real_pricing_and_hide_unavailable_or_unclassified(self):
        coating = LensCoating.objects.create(code="AG", name="Anti glare")
        self.zero.coatings.add(coating)
        LensPriceRule.objects.create(lens=self.zero, rule_type="coating", name="Anti glare charge", coating=coating, amount_including_gst="100")
        response = self.client.get(reverse("lenses:packages"), {"sku": self.frame.sku})
        packages = response.json()["packages"]
        self.assertEqual({item["family"] for item in packages}, {"zero", "power"})
        self.assertEqual(next(item for item in packages if item["family"] == "zero")["price_including_gst"], "600.00")
        self.power.package_type = ""
        self.power.save()
        self.zero.offer.status = "sold_out"
        self.zero.offer.save()
        self.assertEqual(self.client.get(reverse("lenses:packages"), {"sku": self.frame.sku}).json()["packages"], [])

    def test_zero_power_reaches_checkout_without_prescription_and_snapshots_lenses(self):
        added = self.add()
        self.assertEqual(added.status_code, 201, added.content)
        cart = added.json()["cart"]
        self.assertTrue(cart["validation"]["checkout_ready"])
        self.assertEqual(cart["totals"]["subtotal_including_gst"], "1500.00")
        self.assertIsNone(cart["items"][0]["powered_configuration"]["prescription"])
        checkout = self.checkout()
        self.assertEqual(checkout.status_code, 201, checkout.content)
        item = checkout.json()["order"]["items"][0]
        self.assertEqual(item["configuration_snapshot"]["lens"]["package_label"], "Anti-glare")
        self.assertIsNone(item["configuration_snapshot"]["prescription_id"])

    def test_pending_selection_survives_refresh_and_prices_after_team_approval(self):
        prescription = self.manual()
        added = self.add(self.power, prescription)
        self.assertEqual(added.status_code, 201, added.content)
        cart = self.client.get(reverse("retail_cart:current")).json()["cart"]
        self.assertFalse(cart["validation"]["checkout_ready"])
        self.assertEqual(cart["items"][0]["powered_configuration"]["lens"]["id"], self.power.pk)
        prescription.status = "approved"
        prescription.save()
        cart = self.client.get(reverse("retail_cart:current")).json()["cart"]
        self.assertTrue(cart["validation"]["checkout_ready"], cart)
        self.assertEqual(cart["totals"]["subtotal_including_gst"], "1500.00")

    def test_incompatible_approved_powers_cannot_be_ordered(self):
        prescription = self.manual(**{"right-sphere": "-8"})
        added = self.add(self.power, prescription)
        self.assertEqual(added.status_code, 201)
        prescription.status = "approved"
        prescription.save()
        cart = self.client.get(reverse("retail_cart:current")).json()["cart"]
        self.assertFalse(cart["validation"]["checkout_ready"])
        self.assertIn("powered_configuration_invalid", {issue["code"] for issue in cart["validation"]["issues"]})

    def test_retry_add_is_idempotent_and_changed_selection_is_rejected(self):
        key = uuid4()
        self.assertEqual(self.add(key=key).status_code, 201)
        self.assertEqual(self.add(key=key).status_code, 201)
        self.assertEqual(RetailCartItem.objects.count(), 1)
        prescription = self.manual()
        self.assertEqual(self.add(self.power, prescription, key).status_code, 400)
        self.assertEqual(RetailCartItem.objects.count(), 1)

    def test_cannot_use_another_customers_prescription_or_omit_power(self):
        prescription = self.manual()
        other = get_user_model().objects.create_user(username="other-lens-shopper")
        prescription.user = other
        prescription.save()
        self.assertEqual(self.add(self.power, prescription).status_code, 404)
        self.assertEqual(self.add(self.power).status_code, 400)
        self.assertFalse(RetailCartItem.objects.exists())
