from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event
from time import monotonic

from django.contrib.auth import get_user_model
from django.db import connection, connections, transaction
from django.test import Client, TransactionTestCase, skipUnlessDBFeature

from apps.catalog.models import Brand, Colour, ProductDesign, ProductOffer, ProductVariant
from apps.retail_cart.models import RetailCart, RetailCartItem
from apps.retail_cart.services import add_standard_offer, get_or_create_open_retail_cart


@skipUnlessDBFeature("has_select_for_update")
class PostgreSQLCartConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="cart-concurrency-customer")
        design = ProductDesign.objects.create(
            name="Cart concurrency accessory", kind=ProductDesign.Kind.ACCESSORY,
            brand=Brand.objects.create(name="Concurrency brand"), status=ProductDesign.Status.ACTIVE,
        )
        variant = ProductVariant.objects.create(
            design=design, colour=Colour.objects.create(name="Black"),
            stock_mode=ProductVariant.StockMode.QUANTITY, stock_quantity=20,
        )
        self.offer = ProductOffer.objects.create(
            variant=variant, offer_type=ProductOffer.OfferType.ACCESSORY,
            mrp_including_gst=Decimal("700"), selling_price_including_gst=Decimal("500"),
            gst_rate=Decimal("18"), status=ProductOffer.Status.AVAILABLE,
        )
        self.cart = get_or_create_open_retail_cart(user=self.user)
        self.client.force_login(self.user)

    def hold_cart(self, locked, release):
        try:
            with transaction.atomic():
                RetailCart.objects.select_for_update().get(pk=self.cart.pk)
                locked.set()
                if not release.wait(10):
                    raise TimeoutError("The test did not release its cart lock.")
        finally:
            connections.close_all()

    def test_locked_cart_returns_retryable_error_and_recovers(self):
        locked, release = Event(), Event()
        with ThreadPoolExecutor(max_workers=1) as executor:
            holder = executor.submit(self.hold_cart, locked, release)
            self.assertTrue(locked.wait(3))
            try:
                start = monotonic()
                response = self.client.get("/backend/cart/")
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()["error"]["code"], "cart_busy")
                self.assertEqual(response["Retry-After"], "2")
                self.assertLess(monotonic() - start, 5)
            finally:
                release.set()
                holder.result(timeout=3)
        response = self.client.post("/backend/cart/items/standard/", {"sku": self.offer.sku, "quantity": 1})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(RetailCartItem.objects.get(cart=self.cart).quantity, 1)

    def test_badge_read_does_not_wait_for_cart_write_lock(self):
        add_standard_offer(cart=self.cart, offer=self.offer, quantity=2)
        locked, release = Event(), Event()
        with ThreadPoolExecutor(max_workers=1) as executor:
            holder = executor.submit(self.hold_cart, locked, release)
            self.assertTrue(locked.wait(3))
            try:
                start = monotonic()
                response = self.client.get("/backend/cart/summary/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["item_count"], 2)
                self.assertLess(monotonic() - start, 1)
            finally:
                release.set()
                holder.result(timeout=3)
        self.cart.refresh_from_db()
        self.assertIsNone(self.cart.last_validated_at)

    def test_parallel_adds_and_cart_read_preserve_both_items(self):
        def request(add):
            try:
                client = Client()
                client.force_login(get_user_model().objects.get(pk=self.user.pk))
                if add:
                    return client.post("/backend/cart/items/standard/", {"sku": self.offer.sku, "quantity": 1}).status_code
                return client.get("/backend/cart/").status_code
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(request, add) for add in (True, False, True)]
            self.assertEqual(sorted(f.result(timeout=10) for f in futures), [200, 201, 201])
        self.assertEqual(RetailCartItem.objects.get(cart=self.cart).quantity, 2)
        self.offer.variant.refresh_from_db()
        self.assertEqual(self.offer.variant.stock_quantity, 20)
