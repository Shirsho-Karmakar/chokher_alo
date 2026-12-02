import { expect, test, type Page } from "@playwright/test";

async function login(page: Page, wholesale = false, next = "/shop") {
  await page.goto(`${wholesale ? "/wholesale/login" : "/login"}?next=${encodeURIComponent(next)}`);
  await page.getByPlaceholder("+91 98765 43210").fill(wholesale ? "+919876543212" : "+919876543211");
  const sent = page.waitForResponse(response => response.url().endsWith("/phone/request/") && response.status() === 201);
  await page.getByRole("button", { name: "Send OTP", exact: true }).click();
  const { development_otp } = await (await sent).json();
  expect(development_otp).toMatch(/^\d{6}$/);
  await page.getByPlaceholder("••••••").fill(development_otp);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForURL(`**${next}`);
}

test("public pages render before JavaScript and unknown URLs return 404", async ({ request }) => {
  const shop = await request.get("/shop");
  expect(shop.status()).toBe(200);
  expect(await shop.text()).toContain("Migration Classic Frame");
  const missing = await request.get("/missing-route");
  expect(missing.status()).toBe(404);
  const api = await request.get("/backend/missing-route/");
  expect(api.status()).toBe(404);
});

test("catalogue navigation, query history, product switching, and metadata", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/shop");
  await expect(page.locator(".product-name")).toHaveCount(2);
  await page.getByRole("combobox", { name: "Sort catalogue" }).selectOption("price_asc");
  await expect(page).toHaveURL(/ordering=price_asc/);
  await page.goBack();
  await expect(page).toHaveURL(/\/shop$/);
  await page.locator(".product-card-info").filter({ hasText: "Migration Classic Frame" }).click();
  await expect(page.getByRole("heading", { name: "Migration Classic Frame", exact: true })).toBeVisible();
  await expect(page).toHaveTitle("Migration Classic Frame | Chokher Alo");
  await page.reload();
  await expect(page.getByRole("heading", { name: "Migration Classic Frame", exact: true })).toBeVisible();
  await page.goto("/shop");
  await page.locator(".product-card-info").filter({ hasText: "Migration Round Frame" }).click();
  await expect(page.getByRole("heading", { name: "Migration Round Frame", exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});

test("OTP, session cookies, cart, COD checkout, orders, invoice, and logout", async ({ page }) => {
  await login(page);
  await page.locator(".product-card-info").filter({ hasText: "Migration Classic Frame" }).click();
  await page.getByRole("button", { name: /Add to bag/ }).click();
  await page.getByRole("button", { name: /^Frame only/ }).click();
  await page.waitForURL("**/cart");
  await expect(page.locator(".cart-items")).toContainText("Migration Classic Frame");
  await page.getByRole("link", { name: "Proceed to checkout" }).click();
  await page.getByRole("radio").nth(1).check();
  const created = page.waitForResponse(response => response.url().endsWith("/retail/checkout/create/"));
  await page.getByRole("button", { name: /Place COD order/ }).click();
  const response = await created;
  expect(response.status()).toBe(201);
  // The successful checkout performs a full document navigation. Read the
  // resulting URL rather than a response body Chromium may already release.
  await page.waitForURL(/\/account\/orders\/[^/]+$/);
  const orderNumber = new URL(page.url()).pathname.split("/").at(-1)!;
  await expect(page.getByRole("link", { name: "Download invoice" })).toHaveAttribute("href", `/backend/retail/orders/${orderNumber}/invoice/`);
  const invoice = await page.request.get(`/backend/retail/orders/${orderNumber}/invoice/`);
  expect(invoice.status()).toBe(200);
  expect(invoice.headers()["content-type"]).toContain("application/pdf");
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Welcome, Test Customer" })).toBeVisible();
  await page.locator(".account-sign-out").getByRole("button", { name: "Sign out" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Sign out", exact: true }).click();
  await page.waitForURL("**/");
  expect((await (await page.request.get("/backend/auth/session/")).json()).authenticated).toBe(false);
});

test("wholesale documents and API isolation", async ({ page }) => {
  await login(page, true, "/wholesale/catalogue");
  for (const path of ["/wholesale/dashboard", "/wholesale/profile", "/wholesale/cart", "/wholesale/orders", "/wholesale/checkout"]) {
    await page.goto(path);
    await expect(page.locator("#storefront-root")).not.toBeEmpty();
    await expect(page.getByText("Checking account access...")).toHaveCount(0);
  }
  const retail = await page.request.get("/backend/cart/");
  expect(retail.status()).toBe(403);
  expect((await retail.json()).error.code).toBe("account_mode_mismatch");
  await page.goto("/shop");
  await expect(page).toHaveURL(/\/wholesale\/catalogue$/);
});

test("prescription upload and protected preview use one API prefix", async ({ page, browser }) => {
  await login(page, false, "/prescription");
  await page.locator('input[type="file"]').setInputFiles({
    name: "migration.png", mimeType: "image/png",
    buffer: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aP1sAAAAASUVORK5CYII=", "base64"),
  });
  const uploaded = page.waitForResponse(response => response.url().endsWith("/prescriptions/upload/") && response.status() === 201);
  await page.getByRole("button", { name: "Upload prescription", exact: true }).click();
  const { prescription } = await (await uploaded).json();
  const expected = `/backend/prescriptions/${prescription.id}/file/?inline=1`;
  await expect(page.locator(`a[href="${expected}"]`)).toBeVisible();
  const preview = await page.request.get(expected);
  expect(preview.status()).toBe(200);
  expect(preview.headers()["cache-control"]).toContain("no-store");
  const anonymous = await browser.newContext();
  try {
    const denied = await anonymous.request.get(new URL(expected, page.url()).href, { maxRedirects: 0 });
    expect(denied.status()).toBe(401);
    expect((await denied.json()).error.code).toBe("authentication_required");
  } finally { await anonymous.close(); }
});
