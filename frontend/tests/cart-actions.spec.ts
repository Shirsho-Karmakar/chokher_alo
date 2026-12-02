import { expect, test, type Page } from "@playwright/test";

async function login(page: Page) {
  await page.goto("/login?next=/shop");
  await page.getByPlaceholder("+91 98765 43210").fill("+919876543211");
  const sent = page.waitForResponse(r => r.url().endsWith("/phone/request/") && r.status() === 201);
  await page.getByRole("button", { name: "Send OTP", exact: true }).click();
  await page.getByPlaceholder("••••••").fill((await (await sent).json()).development_otp);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForURL("**/shop");
  await page.locator(".product-card-info").filter({ hasText: "Migration Classic Frame" }).click();
  await page.getByRole("button", { name: /^Add to bag/ }).click();
  await expect(page.getByRole("heading", { name: "Select lenses", exact: true })).toBeVisible();
}

test("rejected bag reads clear a stale login without a refresh loop", async ({ page }) => {
  let reads = 0;
  await page.route("**/backend/auth/session/", route => route.fulfill({ json: {
    ok: true, authenticated: true, account_mode: "retail", wholesale: null,
    user: { id: 101, first_name: "Test", last_name: "Customer", phone_number: null, email: null, phone_verified: true },
  } }));
  await page.route("**/backend/cart/summary/", route => {
    reads++;
    return route.fulfill({ status: 401, json: { ok: false, error: { code: "authentication_required", message: "Sign in to continue." } } });
  });
  await page.goto("/shop");
  await expect.poll(() => reads).toBeGreaterThan(0);
  // Give the rejection and session refresh time to settle. The old code
  // continuously starts more cart reads during this window.
  await page.waitForTimeout(600);
  expect(reads).toBeLessThanOrEqual(2);
  await expect(page.getByRole("link", { name: "Profile for Test", exact: true })).toHaveCount(0);
  await page.locator(".product-card-info").first().click();
  await page.route("**/backend/cart/items/standard/", route => route.fulfill({ status: 401, json: {
    ok: false, error: { code: "authentication_required", message: "Sign in to continue." },
  } }));
  await page.getByRole("button", { name: /^Add to bag/ }).click();
  await page.getByRole("button", { name: /^Frame only/ }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Fproduct%2F/);
});

test("adding a frame shows progress and the saved item survives bag reload", async ({ page }) => {
  await login(page);
  let posts = 0;
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/backend/cart/items/standard/", async route => {
    posts++;
    await gate;
    await route.continue();
  });
  await page.getByRole("button", { name: /^Frame only/ }).click();
  const adding = page.getByRole("button", { name: /^Adding/ });
  await expect(adding).toBeDisabled();
  await expect(adding).toHaveAttribute("aria-busy", "true");
  await expect.poll(() => posts).toBe(1);
  release();
  await page.waitForURL("**/cart");
  await expect(page.locator(".cart-items")).toContainText("Migration Classic Frame");
  await page.reload();
  await expect(page.locator(".cart-items")).toContainText("Migration Classic Frame");
  expect(posts).toBe(1);
});

test("a rejected add shows an error and permits a retry", async ({ page }) => {
  await login(page);
  let posts = 0;
  await page.route("**/backend/cart/items/standard/", async route => {
    if (++posts === 1) {
      await route.fulfill({ status: 409, json: { ok: false, error: { code: "insufficient_stock", message: "Only one frame is available." } } });
    } else await route.continue();
  });
  await page.getByRole("button", { name: /^Frame only/ }).click();
  await expect(page.getByRole("alert")).toHaveText("Only one frame is available.");
  await expect(page.getByRole("button", { name: /^Frame only/ })).toBeEnabled();
  await page.getByRole("button", { name: /^Frame only/ }).click();
  await page.waitForURL("**/cart");
  await expect(page.locator(".cart-items")).toContainText("Migration Classic Frame");
});

test("a busy cart shows a retry action and recovers", async ({ page }) => {
  await login(page);
  let reads = 0;
  await page.route("**/backend/cart/", async route => {
    if (++reads === 1) await route.fulfill({ status: 503, json: {
      ok: false, error: { code: "cart_busy", message: "Your bag is busy. Please try again in a few seconds." },
    } });
    else await route.continue();
  });
  await page.goto("/cart");
  await expect(page.getByRole("alert")).toContainText("Your bag is busy.");
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(page.locator(".summary-card")).toBeVisible();
  expect(reads).toBe(2);
});

test("a hung add times out without automatically submitting it again", async ({ page }) => {
  await login(page);
  await page.clock.install();
  let posts = 0;
  await page.route("**/backend/cart/items/standard/", () => { posts++; });
  await page.getByRole("button", { name: /^Frame only/ }).click();
  await expect.poll(() => posts).toBe(1);
  await expect(page.getByRole("button", { name: /^Adding/ })).toBeDisabled();
  await page.clock.fastForward(20001);
  await expect(page.getByRole("alert")).toContainText("Check your bag before trying again.");
  await expect(page.getByRole("button", { name: /^Frame only/ })).toBeEnabled();
  expect(posts).toBe(1);
});

test("a hung bag load ends with a retry action", async ({ page }) => {
  await login(page);
  await page.clock.install();
  let reads = 0;
  await page.route("**/backend/cart/", () => { reads++; });
  await page.goto("/cart");
  await expect.poll(() => reads).toBe(1);
  await page.clock.fastForward(20001);
  await expect(page.getByRole("alert")).toContainText("taking longer than expected");
  await expect(page.getByRole("button", { name: "Try again", exact: true })).toBeVisible();
  expect(reads).toBe(1);
});

async function prepareQuantityCart(page: Page, quantity = 1) {
  await login(page);
  const sku = new URL(page.url()).pathname.split("/")[2];
  const csrf = (await page.context().cookies()).find(cookie => cookie.name === "csrftoken")!.value;
  const headers = { "X-CSRFToken": csrf };
  const { cart } = await (await page.request.get("/backend/cart/")).json();
  for (const item of cart.items) {
    expect((await page.request.post(`/backend/cart/items/${item.id}/remove/`, { headers })).ok()).toBe(true);
  }
  expect((await page.request.post("/backend/cart/items/standard/", { headers, form: { sku, quantity } })).ok()).toBe(true);
  await page.goto("/cart");
  await expect(page.getByRole("group", { name: "Quantity for Migration Classic Frame", exact: true })).toBeVisible();
}

test("quantity buttons save totals, block overlapping changes and survive reload", async ({ page }, testInfo) => {
  await prepareQuantityCart(page);
  const quantity = page.getByRole("status", { name: "Current quantity for Migration Classic Frame" });
  const increase = page.getByRole("button", { name: "Increase quantity for Migration Classic Frame" });
  const decrease = page.getByRole("button", { name: "Decrease quantity for Migration Classic Frame" });
  const before = (await (await page.request.get("/backend/cart/")).json()).cart;
  let updates = 0;
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/backend/cart/items/*/quantity/", async route => {
    updates++;
    await gate;
    await route.continue();
  });
  await increase.click();
  await expect.poll(() => updates).toBe(1);
  await expect(increase).toBeDisabled();
  await expect(decrease).toBeDisabled();
  await expect(page.getByRole("button", { name: /^Remove .* from cart$/ })).toBeDisabled();
  await expect(page.getByRole("link", { name: "Proceed to checkout" })).toHaveAttribute("aria-disabled", "true");
  release();
  await expect(quantity).toHaveText("2");
  await expect(increase).toBeEnabled();
  const after = (await (await page.request.get("/backend/cart/")).json()).cart;
  expect(Number(after.totals.subtotal_including_gst)).toBe(Number(before.totals.subtotal_including_gst) * 2);
  await page.reload();
  await expect(quantity).toHaveText("2");
  await decrease.click();
  await expect(quantity).toHaveText("1");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("cart-quantity-controls.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false);
  expect(updates).toBe(2);
});

test("decreasing one asks before removing and cancel or Escape keeps the item", async ({ page }) => {
  await prepareQuantityCart(page);
  const decrease = page.getByRole("button", { name: "Decrease quantity for Migration Classic Frame" });
  let removes = 0;
  await page.route("**/backend/cart/items/*/remove/", route => { removes++; return route.continue(); });
  await decrease.click();
  const dialog = page.getByRole("dialog", { name: "Remove from cart?", exact: true });
  await expect(dialog).toContainText("Are you sure you want to remove this item from your cart?");
  await expect(dialog.getByRole("button", { name: "Keep item" })).toBeFocused();
  expect(removes).toBe(0);
  await dialog.getByRole("button", { name: "Keep item" }).click();
  await expect(decrease).toBeFocused();
  await expect(page.getByRole("status", { name: /^Current quantity/ })).toHaveText("1");
  await decrease.click();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  expect(removes).toBe(0);
  await decrease.click();
  await dialog.getByRole("button", { name: "Yes, remove" }).click();
  await expect(page.locator(".empty-state")).toContainText("Your bag is empty.");
  expect(removes).toBe(1);
  await page.reload();
  expect((await (await page.request.get("/backend/cart/")).json()).cart.items).toHaveLength(0);
});

test("red SVG dustbin confirms removal and a failed request can be retried", async ({ page }, testInfo) => {
  await prepareQuantityCart(page);
  const trash = page.getByRole("button", { name: "Remove Migration Classic Frame from cart" });
  await expect(trash.locator("svg")).toHaveCount(1);
  expect(await trash.locator("svg").evaluate(icon => getComputedStyle(icon).color)).toBe("rgb(190, 53, 53)");
  let removes = 0;
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/backend/cart/items/*/remove/", async route => {
    if (++removes === 1) await route.fulfill({ status: 503, json: { ok: false, error: { code: "cart_busy", message: "Your bag is busy. Please try again." } } });
    else { await gate; await route.continue(); }
  });
  await trash.click();
  const dialog = page.getByRole("dialog", { name: "Remove from cart?", exact: true });
  await page.screenshot({ path: testInfo.outputPath("cart-remove-confirmation.png"), fullPage: true });
  await dialog.getByRole("button", { name: "Keep item" }).click();
  await expect(trash).toBeFocused();
  expect(removes).toBe(0);
  await trash.click();
  await dialog.getByRole("button", { name: "Yes, remove" }).click();
  await expect(dialog.getByRole("alert")).toContainText("Your bag is busy.");
  await expect(page.getByRole("status", { name: /^Current quantity/ })).toHaveText("1");
  await dialog.getByRole("button", { name: "Yes, remove" }).click();
  await expect(dialog.getByRole("button", { name: "Removing…" })).toBeDisabled();
  await expect(dialog.getByRole("button", { name: "Keep item" })).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeVisible();
  release();
  await expect(dialog).toHaveCount(0);
  await expect(page.locator(".empty-state")).toContainText("Your bag is empty.");
  expect(removes).toBe(2);
});

test("quantity increase stops at the supported maximum", async ({ page }) => {
  await prepareQuantityCart(page, 9);
  const increase = page.getByRole("button", { name: "Increase quantity for Migration Classic Frame" });
  await increase.click();
  await expect(page.getByRole("status", { name: /^Current quantity/ })).toHaveText("10");
  await expect(increase).toBeDisabled();
  await expect(page.getByRole("button", { name: "Decrease quantity for Migration Classic Frame" })).toBeEnabled();
  await page.reload();
  await expect(increase).toBeDisabled();
  expect((await (await page.request.get("/backend/cart/")).json()).cart.items[0].quantity).toBe(10);
});
