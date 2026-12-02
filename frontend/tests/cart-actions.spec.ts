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
