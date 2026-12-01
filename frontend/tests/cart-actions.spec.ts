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
  await expect(page.getByRole("button", { name: /^Add to bag/ })).toBeVisible();
}

test("rejected bag reads clear a stale login without a refresh loop", async ({ page }) => {
  let reads = 0;
  await page.route("**/backend/auth/session/", route => route.fulfill({ json: {
    ok: true, authenticated: true, account_mode: "retail", wholesale: null,
    user: { id: 101, first_name: "Test", last_name: "Customer", phone_number: null, email: null, phone_verified: true },
  } }));
  await page.route("**/backend/cart/", route => {
    reads++;
    return route.fulfill({ status: 401, json: { ok: false, error: { code: "authentication_required", message: "Sign in to continue." } } });
  });
  await page.goto("/shop");
  await expect.poll(() => reads).toBeGreaterThan(0);
  // Give the rejection and session refresh time to settle. The old code
  // continuously starts more cart reads during this window.
  await page.waitForTimeout(600);
  expect(reads).toBeLessThanOrEqual(2);
  await expect(page.getByRole("link", { name: "Welcome, Test Customer", exact: true })).toHaveCount(0);
  await page.locator(".product-card-info").first().click();
  await page.route("**/backend/cart/items/standard/", route => route.fulfill({ status: 401, json: {
    ok: false, error: { code: "authentication_required", message: "Sign in to continue." },
  } }));
  await page.getByRole("button", { name: /^Add to bag/ }).click();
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
  await page.getByRole("button", { name: /^Add to bag/ }).click();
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
  await page.getByRole("button", { name: /^Add to bag/ }).click();
  await expect(page.getByRole("alert")).toHaveText("Only one frame is available.");
  await expect(page.getByRole("button", { name: /^Add to bag/ })).toBeEnabled();
  await page.getByRole("button", { name: /^Add to bag/ }).click();
  await page.waitForURL("**/cart");
  await expect(page.locator(".cart-items")).toContainText("Migration Classic Frame");
});
