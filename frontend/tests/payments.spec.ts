import { expect, test, type Page } from "@playwright/test";

async function prepareTestCheckout(page: Page, stubSdk = true) {
  // Exercise our existing checkout handlers without contacting the gateway in CI.
  if (stubSdk) await page.addInitScript(() => {
    (window as any).Razorpay = class {
      constructor(options: unknown) { (window as any).__testCheckoutOptions = options; }
      open() { (window as any).__testCheckoutOpened = ((window as any).__testCheckoutOpened || 0) + 1; }
      close() { (window as any).__testCheckoutClosed = true; }
      on(_event: string, handler: unknown) { (window as any).__testCheckoutFailed = handler; }
    };
  });
  await page.goto("/login?next=/shop");
  await page.getByPlaceholder("+91 98765 43210").fill("+919876543211");
  const sent = page.waitForResponse(response => response.url().endsWith("/phone/request/") && response.status() === 201);
  await page.getByRole("button", { name: "Send OTP", exact: true }).click();
  await page.getByPlaceholder("••••••").fill((await (await sent).json()).development_otp);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForURL("**/shop");
  await expect(page.getByRole("link", { name: "Profile for Test", exact: true })).toHaveClass(/signed-in/);
  await expect(page.locator(".product-card-info").first()).toBeVisible();
  // Each scenario owns its test bag, even when the local smoke DB is reused.
  const cartResponse = await page.request.get("/backend/cart/");
  expect(cartResponse.status()).toBe(200);
  const cart = (await cartResponse.json()).cart;
  const csrf = (await page.context().cookies()).find(cookie => cookie.name === "csrftoken")!.value;
  for (const item of cart.items) {
    const removed = await page.request.post(`/backend/cart/items/${item.id}/remove/`, { headers: { "X-CSRFToken": csrf } });
    expect(removed.status()).toBe(200);
  }
  await page.locator(".product-card-info").first().click();
  await page.getByRole("button", { name: /Add to bag/ }).click();
  await page.getByRole("button", { name: /^Frame only/ }).click();
  await page.waitForURL("**/cart");
  await page.getByRole("link", { name: "Proceed to checkout" }).click();
  let creates = 0;
  await page.route("**/backend/retail/checkout/create/", route => {
    creates++;
    return route.fulfill({ json: {
      ok: true, order: { order_number: creates === 1 ? "PAYMENT-PREVIEW" : `PAYMENT-PREVIEW-${creates}` }, payment_session: {
        provider: "razorpay", key_id: "rzp_test_browser", provider_order_id: creates === 1 ? "order_browser_test" : `order_browser_test_${creates}`,
        amount_subunits: 150000, currency: "INR", receipt: "PAYMENT-PREVIEW",
      },
    } });
  });
  await page.route("**/backend/retail/orders/PAYMENT-PREVIEW/", route => route.fulfill({ json: {
    ok: true, order: { order_number: "PAYMENT-PREVIEW", status: "awaiting_payment", payment_status: "pending" },
  } }));
  await page.route("**/backend/retail/orders/PAYMENT-PREVIEW*/payment-ended/", route => route.fulfill({ json: {
    ok: true, order: { order_number: "PAYMENT-PREVIEW", status: "payment_failed", payment_status: "failed" },
  } }));
}

async function openTestCheckout(page: Page) {
  await prepareTestCheckout(page);
  await page.getByRole("button", { name: "Pay securely", exact: true }).click();
  await expect.poll(() => page.evaluate(() => (window as any).__testCheckoutOpened)).toBe(1);
}

test("closing Razorpay fails the attempt and the next purchase creates a fresh order", async ({ page }) => {
  let creates = 0;
  page.on("request", request => { if (request.url().endsWith("/retail/checkout/create/")) creates++; });
  await openTestCheckout(page);
  const configured = await page.evaluate(() => {
    const options = (window as any).__testCheckoutOptions;
    return { key: options.key, order: options.order_id, amount: options.amount, animated: options.modal.animation, contact: options.prefill.contact };
  });
  expect(configured).toEqual({ key: "rzp_test_browser", order: "order_browser_test", amount: 150000, animated: false, contact: "+919876543211" });
  await page.evaluate(() => (window as any).__testCheckoutOptions.modal.ondismiss());
  await expect(page.locator(".summary-card")).toContainText("Payment window closed");
  await expect(page.getByRole("button", { name: "Pay securely", exact: true })).toBeEnabled();
  await page.getByRole("button", { name: "Pay securely", exact: true }).click();
  await expect.poll(() => page.evaluate(() => (window as any).__testCheckoutOpened)).toBe(2);
  expect(creates).toBe(2);
  expect(await page.evaluate(() => (window as any).__testCheckoutOptions.order_id)).toBe("order_browser_test_2");
});

test("a blocked Razorpay script shows an error before creating an order and can recover", async ({ page }) => {
  let creates = 0;
  page.on("request", request => { if (request.url().endsWith("/retail/checkout/create/")) creates++; });
  await prepareTestCheckout(page, false);
  await page.route("https://checkout.razorpay.com/v1/checkout.js", route => route.abort("blockedbyclient"));
  await page.getByRole("button", { name: "Pay securely", exact: true }).click();
  await expect(page.locator(".summary-card")).toContainText("Razorpay could not load");
  await expect(page.getByRole("button", { name: "Pay securely", exact: true })).toBeEnabled();
  expect(creates).toBe(0);
  await page.unroute("https://checkout.razorpay.com/v1/checkout.js");
  await page.route("https://checkout.razorpay.com/v1/checkout.js", route => route.fulfill({
    contentType: "application/javascript",
    body: "window.Razorpay = class { constructor(options) { window.__testCheckoutOptions = options; } open() { window.__testCheckoutOpened = true; } close() {} on() {} };",
  }));
  await page.getByRole("button", { name: "Pay securely", exact: true }).click();
  await expect.poll(() => page.evaluate(() => (window as any).__testCheckoutOpened)).toBe(true);
  expect(creates).toBe(1);
});

test("a stalled Razorpay script times out without creating an order", async ({ page }) => {
  let creates = 0;
  page.on("request", request => { if (request.url().endsWith("/retail/checkout/create/")) creates++; });
  await prepareTestCheckout(page, false);
  await page.clock.install();
  await page.route("https://checkout.razorpay.com/v1/checkout.js", () => {});
  const requested = page.waitForRequest("https://checkout.razorpay.com/v1/checkout.js");
  await page.getByRole("button", { name: "Pay securely", exact: true }).click();
  await requested;
  await page.clock.fastForward(15001);
  await expect(page.locator(".summary-card")).toContainText("Razorpay could not load");
  await expect(page.getByRole("button", { name: "Pay securely", exact: true })).toBeEnabled();
  expect(creates).toBe(0);
});

test("provider failures finalize the attempt and allow a fresh checkout", async ({ page }) => {
  let failureRequests = 0;
  page.on("request", request => { if (request.url().endsWith("/payment-ended/")) failureRequests++; });
  await openTestCheckout(page);
  await page.evaluate(() => {
    (window as any).__testCheckoutFailed({ error: { description: "Test payment could not be completed." } });
    (window as any).__testCheckoutOptions.modal.ondismiss();
  });
  await expect(page.locator(".summary-card")).toContainText("Test payment could not be completed.");
  await expect(page.getByRole("button", { name: "Pay securely", exact: true })).toBeEnabled();
  expect(await page.evaluate(() => (window as any).__testCheckoutClosed)).toBe(true);
  expect(failureRequests).toBe(1);
  await expect(page.getByRole("radio").nth(1)).toBeEnabled();
});

test("a payment window initialization error also finalizes the order", async ({ page }) => {
  await prepareTestCheckout(page);
  await page.evaluate(() => {
    (window as any).Razorpay = class { constructor() { throw new Error("Provider initialization failed"); } };
  });
  const finalized = page.waitForRequest(request => request.url().endsWith("/payment-ended/"));
  await page.getByRole("button", { name: "Pay securely", exact: true }).click();
  expect((await finalized).postData()).toContain("reason=initialization_failed");
  await expect(page.locator(".summary-card")).toContainText("The payment window could not open");
  await expect(page.getByRole("button", { name: "Pay securely", exact: true })).toBeEnabled();
});

test("uncertain confirmation checks server status and never reopens a failed payment", async ({ page }) => {
  await openTestCheckout(page);
  await page.route("**/backend/retail/payments/razorpay/confirm/", route => route.fulfill({ status: 502, json: {
    ok: false, error: { code: "provider_unavailable", message: "Confirmation is temporarily unavailable." },
  } }));
  await page.evaluate(() => { void (window as any).__testCheckoutOptions.handler({
    razorpay_order_id: "order_browser_test", razorpay_payment_id: "pay_browser_test", razorpay_signature: "test_signature",
  }); });
  await expect(page.getByRole("button", { name: "Check payment status", exact: true })).toBeEnabled();
  await page.route("**/backend/retail/orders/PAYMENT-PREVIEW/", route => route.fulfill({ json: {
    ok: true, order: { order_number: "PAYMENT-PREVIEW", status: "payment_failed", payment_status: "failed" },
  } }));
  await page.getByRole("button", { name: "Check payment status", exact: true }).click();
  await expect(page.locator(".summary-card")).toContainText("This payment attempt has ended");
  await expect(page.getByRole("button", { name: "Pay securely", exact: true })).toBeEnabled();
  expect(await page.evaluate(() => (window as any).__testCheckoutOpened)).toBe(1);
});

test("Razorpay success confirms the payment and opens the order", async ({ page }) => {
  let failureRequests = 0;
  page.on("request", request => { if (request.url().endsWith("/payment-ended/")) failureRequests++; });
  await openTestCheckout(page);
  const order = {
    order_number: "PAYMENT-PREVIEW", status: "confirmed", status_label: "Confirmed",
    payment_status: "paid", payment_status_label: "Paid", payment_method_label: "Razorpay",
    grand_total_including_gst: "1500", subtotal_including_gst: "1500", delivery_fee_including_gst: "0",
    items: [], addresses: [], fulfillment_groups: [], created_at: "2026-11-16T00:00:00Z",
  };
  await page.route("**/backend/retail/payments/razorpay/confirm/", route => route.fulfill({ json: { ok: true, order } }));
  await page.route("**/backend/retail/orders/PAYMENT-PREVIEW/", route => route.fulfill({ json: { ok: true, order } }));
  const confirmation = page.waitForRequest(request => request.url().endsWith("/razorpay/confirm/"));
  await page.evaluate(() => {
    void (window as any).__testCheckoutOptions.handler({
      razorpay_order_id: "order_browser_test", razorpay_payment_id: "pay_browser_test", razorpay_signature: "test_signature",
    });
    // Closing the provider UI while server confirmation is in flight must not
    // turn a successful payment into a cancellation in the merchant page.
    (window as any).__testCheckoutOptions.modal.ondismiss();
  });
  expect((await confirmation).postData()).toContain("razorpay_signature=test_signature");
  await page.waitForURL("**/account/orders/PAYMENT-PREVIEW");
  await expect(page.getByRole("heading", { name: "Confirmed", exact: true })).toBeVisible();
  expect(failureRequests).toBe(0);
});
