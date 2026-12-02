import json
import tempfile
from decimal import Decimal
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.catalog.models import Colour, ProductDesign, ProductOffer, ProductVariant
from apps.wholesale.models import WholesaleAccount
from .assets import vite_assets


@override_settings(DEBUG=False, STOREFRONT_DEMO_CATALOG=False)
class StorefrontTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        design = ProductDesign.objects.create(
            name='Public frame </script><script>alert("x")</script>',
            kind=ProductDesign.Kind.FRAME, status=ProductDesign.Status.ACTIVE,
            description="A public frame description.",
        )
        variant = ProductVariant.objects.create(
            design=design, colour=Colour.objects.create(name="Black"),
            stock_mode=ProductVariant.StockMode.QUANTITY, stock_quantity=5,
        )
        cls.offer = ProductOffer.objects.create(
            variant=variant, offer_type=ProductOffer.OfferType.FRAME_ONLY,
            status=ProductOffer.Status.AVAILABLE,
            mrp_including_gst=Decimal("2000"), selling_price_including_gst=Decimal("1500"),
            gst_rate=Decimal("18"),
        )
        cls.user = get_user_model().objects.create_user(
            username="migration-retail", phone_number="+919876543210", phone_verified=True,
        )

    def test_public_content_and_metadata_exist_without_javascript(self):
        response = self.client.get(f"/product/{self.offer.sku}")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A public frame description.")
        self.assertContains(response, 'property="og:title"')
        self.assertContains(response, f'http://testserver/product/{self.offer.sku}')
        self.assertContains(response, "₹1500.00")
        self.assertContains(response, 'id="storefront-data"')
        self.assertNotContains(response, '<script>alert("x")</script>')
        self.assertContains(response, "\\u003C/script\\u003E")

    def test_html_and_api_share_catalogue_filtering(self):
        for query in ["", "?q=public", "?q=does-not-exist", "?offer_type=sunglasses"]:
            document = self.client.get("/shop" + query)
            api = self.client.get(reverse("catalog:product_list") + query)
            self.assertEqual(document.context["initial"]["catalogue"], api.json())

    def test_products_without_photos_have_a_placeholder_before_javascript(self):
        response = self.client.get("/shop")
        self.assertContains(response, 'class="product-image-placeholder"')
        self.assertContains(response, "Image coming soon")
        self.assertNotContains(response, "frame-01.jpg")

    def test_lenses_are_not_standalone_products_in_documents_or_catalogue(self):
        lenses = []
        for name in ("Ultra Slim 1.67", "Slim 1.60", "Essential 1.56"):
            design = ProductDesign.objects.create(name=name, kind=ProductDesign.Kind.LENS, status=ProductDesign.Status.ACTIVE)
            variant = ProductVariant.objects.create(design=design, colour=self.offer.variant.colour, stock_mode=ProductVariant.StockMode.STATUS_ONLY)
            lenses.append(ProductOffer.objects.create(
                variant=variant, offer_type=ProductOffer.OfferType.LENS,
                status=ProductOffer.Status.AVAILABLE, mrp_including_gst=Decimal("2000"),
                selling_price_including_gst=Decimal("1500"), gst_rate=Decimal("18"),
            ))
        api = self.client.get("/backend/catalogue/products/").json()
        self.assertEqual(api["pagination"]["total_items"], 1)
        self.assertEqual([item["sku"] for item in api["products"]], [self.offer.sku])
        document = self.client.get("/shop")
        sitemap = self.client.get("/sitemap.xml")
        for lens in lenses:
            self.assertNotContains(document, lens.variant.design.name)
            self.assertNotContains(sitemap, f"/product/{lens.sku}")
            self.assertEqual(self.client.get(f"/product/{lens.sku}").status_code, 404)
            self.assertEqual(self.client.get(f"/backend/catalogue/products/{lens.sku}/").status_code, 404)
            self.assertTrue(ProductOffer.objects.filter(pk=lens.pk, is_active=True).exists())
        filtered = self.client.get("/backend/catalogue/products/?offer_type=lens").json()
        self.assertEqual(filtered["pagination"]["total_items"], 0)
        filters = self.client.get("/backend/catalogue/filters/").json()["filters"]
        self.assertNotIn("lens", [item["value"] for item in filters["offer_types"]])

    def test_invalid_catalogue_queries_and_missing_products_have_correct_status(self):
        for path, status in [("/shop?page=500", 404), ("/shop?page=-1", 400),
                             ("/product/missing", 404), ("/not-a-route", 404)]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, status)
                self.assertContains(response, "noindex,follow", status_code=status)
                self.assertEqual(response["Cross-Origin-Opener-Policy"], "same-origin-allow-popups")

    def test_api_and_missing_assets_never_return_the_app(self):
        response = self.client.get("/backend/not-a-route/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")
        for path in ["/static/missing.js", "/products/missing.png"]:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 404)
            self.assertNotContains(response, "storefront-root", status_code=404)

    def test_all_document_routes_support_direct_requests(self):
        paths = ["/", "/shop", f"/product/{self.offer.sku}", "/wishlist", "/login", "/signup", "/cart",
                 "/checkout", "/prescription", "/account", "/account/orders",
                 "/account/orders/example", "/wholesale/login"]
        for path in paths:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertContains(response, "storefront-root")
                self.assertEqual(response["Cross-Origin-Opener-Policy"], "same-origin-allow-popups")

    def test_admin_api_and_assets_keep_the_default_opener_policy(self):
        for path in ("/admin/login/", "/admin/not-a-route/", "/backend/auth/session/",
                     "/backend/not-a-route/", "/static/missing.js", "/products/missing.png"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response["Cross-Origin-Opener-Policy"], "same-origin")

    def test_api_mount_and_anonymous_sessions(self):
        self.assertEqual(reverse("accounts:session"), "/backend/auth/session/")
        response = self.client.get("/backend/auth/session/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["authenticated"])
        self.assertContains(self.client.get("/cart"), "storefront-root")
        denied = self.client.get("/backend/cart/")
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(denied.json()["error"]["code"], "authentication_required")

    def test_account_mode_isolation_survives_prefix(self):
        self.client.force_login(self.user)
        WholesaleAccount.objects.create(user=self.user, status='approved')
        session = self.client.session
        session["account_mode"] = "wholesale"
        session.save()
        for path in ["/backend/cart/", "/backend/catalogue/products/", "/backend/prescriptions/"]:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["error"]["code"], "account_mode_mismatch")
        self.assertRedirects(self.client.get("/shop"), "/wholesale/catalogue", fetch_redirect_response=False)
        for path in ["/wholesale/dashboard", "/wholesale/catalogue", "/wholesale/cart",
                     "/wholesale/profile", "/wholesale/checkout", "/wholesale/orders",
                     "/wholesale/orders/example"]:
            response = self.client.get(path)
            self.assertContains(response, "storefront-root")
            self.assertEqual(response["Cross-Origin-Opener-Policy"], "same-origin-allow-popups")
        session = self.client.session
        session["account_mode"] = "retail"
        session.save()
        response = self.client.get("/backend/wholesale/cart/")
        self.assertEqual(response.status_code, 403)
        self.assertRedirects(self.client.get("/wholesale/cart"), "/", fetch_redirect_response=False)

    def test_webhook_aliases_reach_signed_endpoints(self):
        for path in ["/retail/payments/razorpay/webhook/", "/api/wholesale/payments/razorpay/webhook/",
                     "/backend/retail/payments/razorpay/webhook/", "/backend/api/wholesale/payments/razorpay/webhook/"]:
            response = self.client.post(path, data="{}", content_type="application/json")
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["error"]["code"], "webhook_headers_missing")

    def test_no_private_data_in_document_payload(self):
        self.client.force_login(self.user)
        response = self.client.get("/account")
        self.assertNotContains(response, self.user.phone_number)
        self.assertEqual(set(response.context["initial"]), {"path", "search", "demoEnabled"})
        self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_canonical_pagination_and_filtered_page_indexing(self):
        response = self.client.get("/shop?page_size=1")
        self.assertEqual(response.context["robots"], "noindex,follow")
        self.assertEqual(response.context["canonical"], "http://testserver/shop")

    def test_sitemap_and_robots(self):
        response = self.client.get("/sitemap.xml")
        self.assertContains(response, f"http://testserver/product/{self.offer.sku}")
        self.assertNotContains(response, "/account")
        self.assertContains(self.client.get("/robots.txt"), "Disallow: /backend/")

    def test_vite_manifest_includes_dependency_styles_once(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "manifest.json"
            manifest.write_text(json.dumps({
                "main.tsx": {"file": "main.js", "css": ["main.css"], "imports": ["shared"]},
                "shared": {"file": "shared.js", "css": ["shared.css", "main.css"]},
            }))
            with override_settings(STOREFRONT_MANIFEST=manifest, STOREFRONT_VITE_DEV_SERVER=""):
                assets = vite_assets()
            self.assertEqual(assets["scripts"], ["/static/storefront/main.js"])
            self.assertEqual(assets["styles"], ["/static/storefront/shared.css", "/static/storefront/main.css"])
            self.assertEqual(assets["preloads"], ["/static/storefront/shared.js"])


@override_settings(RAZORPAY_KEY_ID="rzp_test_migration", RAZORPAY_KEY_SECRET="migration-key",
                   RAZORPAY_WEBHOOK_SECRET="migration-webhook")
class RetailPaymentMigrationTests(TestCase):
    def setUp(self):
        from apps.locations.models import Address, ServiceablePincode
        from apps.retail_orders.models import RetailCheckoutPolicy
        from apps.retail_cart.services import add_standard_offer, get_or_create_open_retail_cart

        self.user = get_user_model().objects.create_user(
            username="migration-payment", phone_number="+919876543219", phone_verified=True,
        )
        self.address = Address.objects.create(
            user=self.user, recipient_name="Payment Test", phone_number=self.user.phone_number,
            address_line_1="1 Test Street", city="Kolkata", district="Kolkata", state="WB", postal_code="700001",
        )
        ServiceablePincode.objects.create(postal_code="700001", state="WB", status="active")
        RetailCheckoutPolicy.objects.create(name="Migration payment", free_delivery_threshold_including_gst=5000)
        design = ProductDesign.objects.create(name="Payment frame", kind="frame", status="active")
        self.variant = ProductVariant.objects.create(
            design=design, colour=Colour.objects.create(name="Payment Black"), stock_mode="quantity", stock_quantity=10,
        )
        offer = ProductOffer.objects.create(
            variant=self.variant, offer_type="frame_only", status="available",
            mrp_including_gst=2000, selling_price_including_gst=1500, gst_rate=18,
        )
        self.cart = get_or_create_open_retail_cart(user=self.user)
        add_standard_offer(cart=self.cart, offer=offer, quantity=1)
        self.client.force_login(self.user)

    def test_online_checkout_confirmation_and_duplicate_signed_webhooks(self):
        import hashlib
        import hmac
        from unittest.mock import patch
        from apps.retail_orders.models import RetailOrder

        with patch("apps.retail_orders.services.RazorpayGateway.create_order", return_value={
            "id": "order_migration", "amount": 150000, "currency": "INR", "status": "created",
        }):
            created = self.client.post("/backend/retail/checkout/create/", {
                "fulfillment_method": "delivery", "payment_method": "razorpay",
                "shipping_address_id": self.address.pk,
            })
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(created.json()["payment_session"]["provider_order_id"], "order_migration")
        payment = {"id": "pay_migration", "order_id": "order_migration", "amount": 150000,
                   "currency": "INR", "status": "captured", "captured": True}
        signature = hmac.new(b"migration-key", b"order_migration|pay_migration", hashlib.sha256).hexdigest()
        with patch("apps.retail_orders.views.RazorpayGateway.fetch_payment", return_value=payment):
            confirmed = self.client.post("/backend/retail/payments/razorpay/confirm/", {
                "razorpay_order_id": "order_migration", "razorpay_payment_id": "pay_migration",
                "razorpay_signature": signature,
            })
        self.assertEqual(confirmed.status_code, 200, confirmed.content)
        order = RetailOrder.objects.get(order_number=created.json()["order"]["order_number"])
        self.assertEqual(order.payment_status, "paid")
        raw = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": payment}}})
        webhook_signature = hmac.new(b"migration-webhook", raw.encode(), hashlib.sha256).hexdigest()
        for _ in range(2):
            response = self.client.post("/backend/retail/payments/razorpay/webhook/", data=raw,
                                        content_type="application/json", HTTP_X_RAZORPAY_SIGNATURE=webhook_signature,
                                        HTTP_X_RAZORPAY_EVENT_ID="migration-event")
            self.assertEqual(response.status_code, 200, response.content)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 9)
