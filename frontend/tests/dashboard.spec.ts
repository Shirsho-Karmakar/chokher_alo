import { expect, test, type Page } from "@playwright/test";

async function customerLogin(page: Page) {
  await page.goto("/login?next=/prescription");
  await page.getByPlaceholder("+91 98765 43210").fill("+919876543211");
  const sent = page.waitForResponse(r => r.url().endsWith("/phone/request/") && r.status() === 201);
  await page.getByRole("button", { name: "Send OTP", exact: true }).click();
  const { development_otp } = await (await sent).json();
  await page.getByPlaceholder("••••••").fill(development_otp);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForURL("**/prescription");
  await expect(page.locator('input[type="file"]')).toBeVisible();
}

async function ownerLogin(page: Page) {
  await page.goto("/admin-dashboard");
  await page.getByLabel("Username:", { exact: true }).fill("browser-test-admin");
  await page.getByLabel("Password:", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your business at a glance" })).toBeVisible();
}

async function customerPost(page: Page, path: string, form: Record<string, string>) {
  const cookies = await page.context().cookies();
  const token = cookies.find(cookie => cookie.name === "csrftoken")!.value;
  return page.request.post("/backend" + path, { form, headers: { "X-CSRFToken": token } });
}

test("owner dashboard reviews a real customer upload and preserves customer login", async ({ page, context }, testInfo) => {
  await customerLogin(page);
  await page.locator('input[type="file"]').setInputFiles({
    name: "dashboard-prescription.png", mimeType: "image/png",
    buffer: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aP1sAAAAASUVORK5CYII=", "base64"),
  });
  const uploaded = page.waitForResponse(r => r.url().endsWith("/prescriptions/upload/") && r.status() === 201);
  await page.getByRole("button", { name: "Upload prescription", exact: true }).click();
  const { prescription } = await (await uploaded).json();
  const owner = await context.newPage();
  await ownerLogin(owner);
  const dashboardStyles = await owner.request.get("/static/dashboard/dashboard.css");
  expect(dashboardStyles.status()).toBe(200);
  await owner.goto(`/admin-dashboard/prescriptions/${prescription.id}/`);
  await expect(owner.locator('iframe[title="Customer prescription upload"]')).toBeVisible();
  const file = await owner.request.get(`/admin-dashboard/prescriptions/${prescription.id}/file/`);
  expect(file.status()).toBe(200);
  expect(file.headers()["cache-control"]).toContain("no-store");
  await owner.locator("#id_right-sphere").fill("-1.25");
  await owner.locator("#id_left-sphere").fill("-0.75");
  await owner.getByLabel("Status:", { exact: true }).selectOption("approved");
  await owner.getByLabel("Admin notes:", { exact: true }).fill("Private dashboard browser note");
  await owner.getByRole("button", { name: "Save prescription review" }).click();
  await expect(owner.getByRole("status")).toContainText("Prescription review saved");
  await expect(owner.locator("#id_right-sphere")).toHaveValue("-1.25");
  await owner.screenshot({ path: testInfo.outputPath("prescription-review.png"), fullPage: true });
  expect(await owner.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
  const result = await page.request.get(`/backend/prescriptions/${prescription.id}/`);
  expect(result.status()).toBe(200);
  const data = await result.json();
  expect(data.prescription.status).toBe("approved");
  expect(await result.text()).not.toContain("Private dashboard browser note");
  const session = await page.request.get("/backend/auth/session/");
  expect((await session.json()).user.phone_number).toBe("+919876543211");
  await owner.goto("/admin-dashboard");
  await owner.screenshot({ path: testInfo.outputPath("owner-dashboard.png"), fullPage: true });
  const overflow = await owner.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(overflow).toBe(false);
  await owner.close();
});

test("owner dispatches an order and the open customer page refreshes its tracking", async ({ page, context }) => {
  await customerLogin(page);
  const cart = await (await page.request.get("/backend/cart/")).json();
  for (const item of cart.cart.items) {
    expect((await customerPost(page, `/cart/items/${item.id}/remove/`, {})).ok()).toBe(true);
  }
  const catalogue = await (await page.request.get("/backend/catalogue/products/")).json();
  const added = await customerPost(page, "/cart/items/standard/", { sku: catalogue.products[0].sku, quantity: "1" });
  expect(added.ok()).toBe(true);
  const addresses = await (await page.request.get("/backend/locations/addresses/")).json();
  const created = await customerPost(page, "/retail/checkout/create/", {
    fulfillment_method: "delivery", payment_method: "cod", shipping_address_id: String(addresses.addresses[0].id), billing_same_as_shipping: "true",
  });
  expect(created.status()).toBe(201);
  const { order } = await created.json();
  await page.goto(`/account/orders/${order.order_number}`);
  await expect(page.getByRole("heading", { name: "Order tracking" })).toBeVisible();
  const owner = await context.newPage();
  await ownerLogin(owner);
  const ownerPath = `/admin-dashboard/orders/${order.order_number}/`;
  await owner.goto(ownerPath);
  let updateRequests = 0;
  owner.on("request", request => {
    if (request.method() === "POST" && new URL(request.url()).pathname === ownerPath) updateRequests++;
  });
  const updateStatus = async (label: string, before: string, after: string) => {
    await owner.bringToFront();
    const button = owner.getByRole("button", { name: label, exact: true });
    const beforeRequests = updateRequests;
    let confirmation = "";
    owner.once("dialog", async dialog => {
      expect(dialog.type()).toBe("confirm");
      confirmation = dialog.message();
      await dialog.dismiss();
    });
    await button.click();
    expect(confirmation).toContain(order.order_number);
    expect(confirmation).toContain(label);
    expect(updateRequests).toBe(beforeRequests);
    const unchanged = await (await page.request.get(`/backend/retail/orders/${order.order_number}/`)).json();
    expect(unchanged.order.status).toBe(before);
    if (label === "Mark as dispatched") {
      await expect(owner.getByLabel("Carrier name:")).toHaveValue("Dashboard Courier");
      await expect(owner.getByLabel("Tracking number:")).toHaveValue("DASH-TRACK-123");
      await expect(owner.getByLabel("Note:", { exact: true })).toHaveValue("Private shipping instruction");
    }
    owner.once("dialog", async dialog => { await dialog.accept(); });
    await button.click();
    await expect(owner.locator(".order-banner .badge")).toHaveClass(`badge ${after}`);
    expect(updateRequests).toBe(beforeRequests + 1);
    const updated = await (await page.request.get(`/backend/retail/orders/${order.order_number}/`)).json();
    expect(updated.order.status).toBe(after);
  };
  await updateStatus("Start processing", "confirmed", "processing");
  await updateStatus("Mark as packed", "processing", "packed");
  await owner.getByLabel("Carrier name:").fill("Dashboard Courier");
  await owner.getByLabel("Tracking number:").fill("DASH-TRACK-123");
  await owner.getByLabel("Note:", { exact: true }).fill("Private shipping instruction");
  await updateStatus("Mark as dispatched", "packed", "shipped");
  await expect(owner.getByRole("status")).toContainText("Order updated");
  // Returning to the customer tab refreshes tracking without a navigation.
  await page.bringToFront();
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await expect(page.getByText("Your order has left the shop.", { exact: true })).toBeVisible();
  await expect(page.getByText(/DASH-TRACK-123/)).toBeVisible();
  await expect(page.getByText("Private shipping instruction")).toHaveCount(0);
  await updateStatus("Mark as delivered / collected", "shipped", "delivered");
  await owner.close();
});

test("owner can manage catalogue records and the dashboard stays private", async ({ page, browser }, testInfo) => {
  const anonymous = await browser.newContext();
  const denied = await anonymous.request.get("http://127.0.0.1:8021/admin-dashboard/manage/brands/new/", { maxRedirects: 0 });
  expect(denied.status()).toBe(302);
  await anonymous.close();
  await ownerLogin(page);
  await page.getByRole("link", { name: "Products & stock", exact: true }).click();
  await page.getByRole("link", { name: /Brands/ }).click();
  await page.getByRole("link", { name: "Add brands", exact: true }).click();
  const brand = `Dashboard ${testInfo.project.name} ${Date.now()}`;
  await page.getByLabel("Name:", { exact: true }).fill(brand);
  await page.getByRole("button", { name: "Save changes", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Changes saved");
  await page.getByRole("link", { name: "Activity history", exact: true }).click();
  await expect(page.getByText(brand, { exact: false }).first()).toBeVisible();
  await page.getByRole("link", { name: "Lenses & pricing", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Lens pricing rules", exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Store settings", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Delivery PIN codes", exact: true })).toBeVisible();
});

test("owner analytics charts render with accessible breakdowns and period filtering", async ({ page }, testInfo) => {
  await ownerLogin(page);
  const analytics = page.getByRole("region", { name: "Store analytics", exact: true });
  await expect(analytics.getByRole("heading", { name: "Order status", exact: true })).toBeVisible();
  await expect(analytics.getByRole("heading", { name: "Payment methods", exact: true })).toBeVisible();
  await expect(analytics.getByRole("heading", { name: "Prescription reviews", exact: true })).toBeVisible();
  await expect(analytics.getByRole("img")).toHaveCount(3);
  await page.getByLabel("Analytics period:", { exact: true }).selectOption("all");
  await page.getByRole("button", { name: "Update charts", exact: true }).click();
  await expect(page).toHaveURL(/period=all/);
  await expect(analytics.locator(".analytics-summary")).toContainText("All time");
  const pie = analytics.locator(".pie-chart:not(.pie-empty)").first();
  await expect(pie).toBeVisible();
  expect(await pie.evaluate(element => getComputedStyle(element).backgroundImage)).toContain("conic-gradient");
  await expect(analytics.locator(".chart-legend").first()).toContainText("%");
  await page.screenshot({ path: testInfo.outputPath("dashboard-analytics.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
  await page.getByLabel("Analytics period:", { exact: true }).selectOption("7");
  await page.getByRole("button", { name: "Update charts", exact: true }).click();
  await expect(page).toHaveURL(/period=7/);
  await expect(analytics.locator(".analytics-summary")).toContainText("Last 7 days");
});

test("owner can cancel or confirm permanent deletion of an unused prescription", async ({ page, context }, testInfo) => {
  await customerLogin(page);
  await page.locator('input[type="file"]').setInputFiles({
    name: "delete-prescription.png", mimeType: "image/png",
    buffer: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aP1sAAAAASUVORK5CYII=", "base64"),
  });
  const uploaded = page.waitForResponse(r => r.url().endsWith("/prescriptions/upload/") && r.status() === 201);
  await page.getByRole("button", { name: "Upload prescription", exact: true }).click();
  const { prescription } = await (await uploaded).json();
  const owner = await context.newPage();
  await ownerLogin(owner);
  await owner.goto(`/admin-dashboard/prescriptions/?q=${prescription.id}`);
  await owner.getByRole("link", { name: `Delete prescription ${prescription.id}`, exact: true }).click();
  await expect(owner.getByRole("heading", { name: "Permanently delete this prescription?" })).toBeVisible();
  expect((await page.request.get(`/backend/prescriptions/${prescription.id}/`)).status()).toBe(200);
  await owner.getByRole("link", { name: "Cancel", exact: true }).click();
  await expect(owner.locator("iframe")).toBeVisible();
  await owner.getByRole("link", { name: "Delete prescription", exact: true }).click();
  await owner.getByRole("checkbox").check();
  await owner.screenshot({ path: testInfo.outputPath("prescription-delete-confirmation.png"), fullPage: true });
  expect(await owner.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
  await owner.getByRole("button", { name: "Delete permanently", exact: true }).click();
  await expect(owner).toHaveURL(/\/admin-dashboard\/prescriptions\/$/);
  await expect(owner.getByRole("status")).toContainText(`Prescription #${prescription.id} and its uploaded file were deleted.`);
  expect((await page.request.get(`/backend/prescriptions/${prescription.id}/`)).status()).toBe(404);
  expect((await owner.request.get(`/admin-dashboard/prescriptions/${prescription.id}/file/`)).status()).toBe(404);
  await owner.getByRole("link", { name: "Activity history", exact: true }).click();
  await expect(owner.getByText(`Deleted prescription #${prescription.id}`, { exact: true })).toBeVisible();
  await owner.close();
});
