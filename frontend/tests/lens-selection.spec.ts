import { expect, test, type Page } from "@playwright/test";

async function customerPost(page: Page, path: string, form: Record<string, string> = {}) {
  const token = (await page.context().cookies()).find(cookie => cookie.name === "csrftoken")!.value;
  return page.request.post(`/backend${path}`, { form, headers: { "X-CSRFToken": token } });
}

async function start(page: Page) {
  await page.goto("/login?next=/shop");
  await page.getByPlaceholder("+91 98765 43210").fill("+919876543211");
  const sent = page.waitForResponse(response => response.url().endsWith("/phone/request/") && response.status() === 201);
  await page.getByRole("button", { name: "Send OTP", exact: true }).click();
  await page.getByPlaceholder("••••••").fill((await (await sent).json()).development_otp);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForURL("**/shop");
  await expect(page.locator(".product-card-info").first()).toBeVisible();
  const { cart } = await (await page.request.get("/backend/cart/")).json();
  for (const item of cart.items) expect((await customerPost(page, `/cart/items/${item.id}/remove/`)).ok()).toBe(true);
  await page.locator(".product-card-info").filter({ hasText: "Migration Classic Frame" }).click();
  await expect(page.getByRole("button", { name: /Add prescription lenses/ })).toHaveCount(0);
  await page.getByRole("button", { name: /^Add to bag/ }).click();
  await expect(page.getByRole("heading", { name: "Select lenses", exact: true })).toBeVisible();
}

async function ownerLogin(page: Page) {
  await page.goto("/admin-dashboard");
  await page.getByLabel("Username:", { exact: true }).fill("browser-test-admin");
  await page.getByLabel("Password:", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your business at a glance" })).toBeVisible();
}

test("all lens categories and package choices render, reload and support back navigation", async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await start(page);
  for (const name of ["With power", "Zero power", "Progressive / Bifocals", "Frame only"]) await expect(page.getByRole("button", { name: new RegExp(`^${name}`) })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("lens-types.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
  await page.getByRole("button", { name: /^Progressive \/ Bifocals/ }).click();
  for (const name of ["Regular Bifocal D", "Circular Bifocal KT", "Anti-glare Progressive", "Blue ray cut Progressive"]) await expect(page.getByRole("button", { name: new RegExp(`^${name}`) })).toBeEnabled();
  await page.getByRole("button", { name: /^Regular Bifocal D/ }).click();
  await page.getByRole("button", { name: /^Enter power manually/ }).click();
  await expect(page.getByLabel("ADD power", { exact: true })).toHaveCount(2);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Regular Bifocal D", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "← Change lens package" }).click();
  await page.getByRole("button", { name: "← Change lens type" }).click();
  await page.getByRole("button", { name: /^With power/ }).click();
  await expect(page.getByRole("button", { name: /^Anti-glare/ })).toBeEnabled();
  await expect(page.getByRole("button", { name: /^Blue ray cut/ })).toBeEnabled();
  expect(errors).toEqual([]);
});

test("frame only goes directly to the cart", async ({ page }) => {
  await start(page);
  await page.getByRole("button", { name: /^Frame only/ }).click();
  await page.waitForURL("**/cart");
  const { cart } = await (await page.request.get("/backend/cart/")).json();
  expect(cart.items).toHaveLength(1);
  expect(cart.items[0].powered_configuration).toBeNull();
  expect(cart.validation.checkout_ready).toBe(true);
});

test("zero power adds the frame and lenses and completes COD checkout without powers", async ({ page, context }) => {
  await start(page);
  await page.getByRole("button", { name: /^Zero power/ }).click();
  await expect(page.getByRole("button", { name: /^Anti-glare/ })).toBeEnabled();
  await page.getByRole("button", { name: /^Blue cut lenses/ }).click();
  await expect(page.getByText("Zero-power lenses do not need a prescription.")).toBeVisible();
  await page.getByRole("button", { name: "Add to bag", exact: true }).click();
  await page.waitForURL("**/cart");
  await expect(page.locator(".cart-lens-details")).toContainText("Blue ray cut");
  await expect(page.locator(".cart-lens-details")).toContainText("Zero power");
  await page.getByRole("link", { name: "Proceed to checkout" }).click();
  await page.getByRole("radio").nth(1).check();
  const created = page.waitForResponse(response => response.url().endsWith("/retail/checkout/create/"));
  await page.getByRole("button", { name: /Place COD order/ }).click();
  expect((await created).status()).toBe(201);
  await page.waitForURL(/\/account\/orders\/[^/]+$/);
  await expect(page.locator(".order-items-card")).toContainText("Blue ray cut");
  const orderNumber = new URL(page.url()).pathname.split("/").at(-1)!;
  const owner = await context.newPage();
  await ownerLogin(owner);
  await owner.goto(`/admin-dashboard/orders/${orderNumber}/`);
  await expect(owner.locator(".queue-item")).toContainText("Blue ray cut");
  await expect(owner.locator(".queue-item")).toContainText("Zero power");
  await owner.close();
});

test("manual powers stay in the bag through team approval and become checkout ready", async ({ page, context }, testInfo) => {
  await start(page);
  await page.getByRole("button", { name: /^With power/ }).click();
  await page.getByRole("button", { name: /^Anti-glare/ }).click();
  await page.getByRole("button", { name: /^Enter power manually/ }).click();
  await page.locator("#right-sphere").fill("-1.25");
  await page.locator("#left-sphere").fill("-0.75");
  await page.locator("#right-cylinder").fill("-0.50");
  await page.locator("#right-axis").fill("90");
  await page.screenshot({ path: testInfo.outputPath("manual-powers.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
  const submitted = page.waitForResponse(response => response.url().endsWith("/prescriptions/manual/") && response.status() === 201);
  await page.getByRole("button", { name: "Submit powers for review" }).click();
  const { prescription } = await (await submitted).json();
  await expect(page.getByRole("table")).toContainText("-1.25");
  await page.getByRole("button", { name: "Add to bag", exact: true }).click();
  await page.waitForURL("**/cart");
  await page.reload();
  await expect(page.locator(".cart-lens-details")).toContainText("Pending review");
  await expect(page.getByRole("link", { name: "Proceed to checkout" })).toHaveAttribute("aria-disabled", "true");
  const owner = await context.newPage();
  await ownerLogin(owner);
  await owner.goto(`/admin-dashboard/prescriptions/${prescription.id}/`);
  await expect(owner.getByRole("heading", { name: "Manually entered powers" })).toBeVisible();
  await expect(owner.locator("#id_right-sphere")).toHaveValue("-1.25");
  await expect(owner.locator("iframe")).toHaveCount(0);
  await owner.getByLabel("Status:", { exact: true }).selectOption("approved");
  await owner.getByRole("button", { name: "Save prescription review" }).click();
  await expect(owner.getByRole("status")).toContainText("Prescription review saved");
  await page.reload();
  await expect(page.locator(".cart-lens-details")).toContainText("Approved");
  await expect(page.locator(".cart-lens-details")).not.toContainText("Price after review");
  await expect(page.getByRole("link", { name: "Proceed to checkout" })).toHaveAttribute("aria-disabled", "false");
  const { cart } = await (await page.request.get("/backend/cart/")).json();
  expect(cart.items).toHaveLength(1);
  expect(cart.totals.subtotal_including_gst).toBe("2000.00");
  await owner.close();
});

test("an uploaded prescription lets the team transcribe both powers", async ({ page, context }) => {
  await start(page);
  await page.getByRole("button", { name: /^With power/ }).click();
  await page.getByRole("button", { name: /^Blue ray cut/ }).click();
  await page.getByRole("button", { name: /^Upload prescription/ }).click();
  await page.getByLabel("Prescription image or PDF", { exact: true }).setInputFiles({ name: "powers.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 browser fixture") });
  const uploaded = page.waitForResponse(response => response.url().endsWith("/prescriptions/upload/") && response.status() === 201);
  await page.getByRole("button", { name: "Upload for team review" }).click();
  const { prescription } = await (await uploaded).json();
  expect(prescription.eye_values).toEqual([]);
  await page.getByRole("button", { name: "Add to bag", exact: true }).click();
  await page.waitForURL("**/cart");
  const owner = await context.newPage();
  await ownerLogin(owner);
  await owner.goto(`/admin-dashboard/prescriptions/${prescription.id}/`);
  await expect(owner.locator('iframe[title="Customer prescription upload"]')).toBeVisible();
  await owner.locator("#id_right-sphere").fill("-2");
  await owner.locator("#id_left-sphere").fill("-1.5");
  await owner.getByLabel("Status:", { exact: true }).selectOption("approved");
  await owner.getByRole("button", { name: "Save prescription review" }).click();
  await expect(owner.getByRole("status")).toContainText("Prescription review saved");
  await page.reload();
  await expect(page.getByRole("link", { name: "Proceed to checkout" })).toHaveAttribute("aria-disabled", "false");
  await page.goto("/prescription");
  const card = page.locator(".prescription-card").filter({ hasText: `Prescription #${prescription.id}` });
  await expect(card.getByRole("table")).toContainText("-2.00");
  await owner.close();
});

test("anonymous lens choices survive login", async ({ page }) => {
  await page.goto("/shop");
  await page.locator(".product-card-info").filter({ hasText: "Migration Classic Frame" }).click();
  await page.getByRole("button", { name: /^Add to bag/ }).click();
  await page.getByRole("button", { name: /^With power/ }).click();
  await page.getByRole("button", { name: /^Blue ray cut/ }).click();
  await page.getByRole("link", { name: "Log in with phone", exact: true }).click();
  await page.getByPlaceholder("+91 98765 43210").fill("+919876543211");
  const sent = page.waitForResponse(response => response.url().endsWith("/phone/request/") && response.status() === 201);
  await page.getByRole("button", { name: "Send OTP", exact: true }).click();
  await page.getByPlaceholder("••••••").fill((await (await sent).json()).development_otp);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Blue ray cut", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Enter power manually/ })).toBeVisible();
});
