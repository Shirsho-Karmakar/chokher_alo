import { expect, test, type Page } from "@playwright/test";
import type { SessionStatus } from "../lib/api-types";

async function loginCustomer(page: Page) {
  await page.goto("/login?next=/account");
  await page.getByPlaceholder("+91 98765 43210").fill("+919876543211");
  const sent = page.waitForResponse(response => response.url().endsWith("/phone/request/") && response.status() === 201);
  await page.getByRole("button", { name: "Send OTP", exact: true }).click();
  const { development_otp } = await (await sent).json();
  await page.getByPlaceholder("••••••").fill(development_otp);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForURL("**/account");
  await expect(page.locator(".account-welcome")).toContainText("Welcome, Test Customer");
}

test("customer and admin stay independent in two tabs, including CSRF and logout", async ({ page, context }) => {
  await loginCustomer(page);
  const administrator = await context.newPage();
  await administrator.goto("/admin/login/");
  await administrator.getByLabel("Username:", { exact: true }).fill("browser-test-admin");
  await administrator.getByLabel("Password:", { exact: true }).fill("browser-test-password");
  await administrator.getByRole("button", { name: "Log in", exact: true }).click();
  await administrator.waitForURL("**/admin/");
  await page.bringToFront();
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.locator(".account-welcome")).toContainText("Welcome, Test Customer");
  await page.reload();
  await expect(page.locator(".account-welcome")).toContainText("Welcome, Test Customer");

  await page.locator(".account-sign-out").getByRole("button", { name: "Sign out", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Sign out", exact: true }).click();
  await administrator.reload();
  await expect(administrator.getByRole("button", { name: "Log out", exact: true })).toBeVisible();
  await expect(administrator.locator("#user-tools")).toContainText("browser-test-admin");

  // A fresh customer login must leave the already open admin logout form valid.
  await loginCustomer(page);
  await administrator.getByRole("button", { name: "Log out", exact: true }).click();
  await expect(administrator.getByText("Thanks for spending some quality time with the web site today.")).toBeVisible();
  await page.bringToFront();
  await page.reload();
  await expect(page.locator(".account-welcome")).toContainText("Welcome, Test Customer");
  await administrator.close();
});

function customer(id = 101, phone = "+919999999991"): SessionStatus {
  return { ok: true, authenticated: true, account_mode: "retail", wholesale: null,
    user: { id, phone_number: phone, phone_verified: true, email: null, first_name: id === 101 ? "First" : "Second", last_name: "Customer" } };
}
const anonymous: SessionStatus = { ok: true, authenticated: false, account_mode: null, user: null, wholesale: null };

async function mockAccount(page: Page) {
  const state = { session: customer(), offline: false };
  await page.route("**/backend/auth/session/", route => state.offline ? route.abort() : route.fulfill({ json: state.session }));
  await page.route("**/backend/cart/summary/", route => route.fulfill({ json: { ok: true, item_count: 0 } }));
  await page.route("**/backend/catalogue/stock-alerts/", route => route.fulfill({ json: { ok: true, alerts: [] } }));
  await page.route("**/backend/locations/addresses/", route => route.fulfill({ json: { ok: true, addresses: [{
    id: 1, label: "Home", recipient_name: state.session.user?.id === 101 ? "First customer" : "Second customer",
    phone_number: state.session.user?.phone_number, address_line_1: "1 Test Street", address_line_2: "",
    landmark: "", city: "Kolkata", district: "Kolkata", state: "WB", postal_code: "700001",
    is_default_delivery: true, is_default_billing: true,
  }] } }));
  await page.goto("/account");
  await expect(page.locator(".account-welcome")).toContainText("Welcome, First Customer");
  await expect(page.locator(".address-name")).toHaveText("First customer");
  return state;
}

test("changing the customer refreshes private data without a page reload", async ({ page }) => {
  const state = await mockAccount(page);
  const previousColour = await page.locator(".header-account-avatar").evaluate(element => getComputedStyle(element).backgroundColor);
  state.session = customer(102, "+919999999992");
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.locator(".account-welcome")).toContainText("Welcome, Second Customer");
  await expect(page.locator(".address-name")).toHaveText("Second customer");
  await expect(page.locator(".header-account-name")).toHaveText("Second");
  await expect.poll(() => page.locator(".header-account-avatar").evaluate(element => getComputedStyle(element).backgroundColor)).not.toBe(previousColour);
  await expect(page.getByText("First customer", { exact: true })).toHaveCount(0);
});

test("expired sessions hide private data and preserve the sign-in destination", async ({ page }) => {
  const state = await mockAccount(page);
  state.session = anonymous;
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByText("Your session has ended. Log in to continue.")).toBeVisible();
  await expect(page.locator(".account-welcome")).toHaveCount(0);
  await expect(page.locator(".address-name")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Log in with phone" })).toHaveAttribute("href", "/login?next=%2Faccount");
});

test("a rejected authenticated action refreshes the shared session immediately", async ({ page }) => {
  const state = await mockAccount(page);
  await page.route("**/backend/locations/addresses/1/deactivate/", route => {
    state.session = anonymous;
    return route.fulfill({ status: 401, json: { ok: false, error: { code: "authentication_required", message: "Sign in to continue." } } });
  });
  page.on("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(page.getByText("Your session has ended. Log in to continue.")).toBeVisible();
  await expect(page.locator(".address-name")).toHaveCount(0);
});

test("temporary connection failures keep the customer identity and recover", async ({ page }) => {
  const state = await mockAccount(page);
  state.offline = true;
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByText("Could not refresh your account. Please try again.")).toBeVisible();
  await expect(page.locator(".account-welcome")).toContainText("Welcome, First Customer");
  await expect(page.locator(".address-name")).toHaveText("First customer");
  state.offline = false;
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(page.getByText("Could not refresh your account. Please try again.")).toHaveCount(0);
});

test("successful logout clears the account even when session refresh is unavailable", async ({ page }) => {
  const state = await mockAccount(page);
  await page.route("**/backend/auth/logout/", route => {
    state.offline = true;
    return route.fulfill({ json: { ok: true } });
  });
  await page.locator(".account-sign-out").getByRole("button", { name: "Sign out", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/$/);
  const account = page.getByRole("link", { name: "Account", exact: true });
  await expect(account).toHaveAttribute("href", "/login");
  await expect(account).not.toHaveClass(/signed-in/);
  await expect(page.locator(".address-name")).toHaveCount(0);
});

test("retail names persist, link to the profile, and sign-out requires confirmation", async ({ page }) => {
  await page.goto("/signup?next=/account");
  await page.getByLabel("Mobile number", { exact: true }).fill("98" + Date.now().toString().slice(-8));
  const send = page.getByRole("button", { name: "Send OTP", exact: true });
  await expect(send).toBeDisabled();
  await page.getByLabel("Full name", { exact: true }).fill("   ");
  await expect(send).toBeDisabled();
  const name = "Ananya Roy Chowdhury";
  await page.getByLabel("Full name", { exact: true }).fill(`  ${name}  `);
  const sent = page.waitForResponse(response => response.url().endsWith("/phone/request/") && response.status() === 201);
  await send.click();
  await page.getByPlaceholder("••••••").fill((await (await sent).json()).development_otp);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForURL("**/account");
  await expect(page.locator(".account-welcome h2")).toHaveText(`Welcome, ${name}`);
  await expect(page.getByText("Your Chokher Alo.", { exact: true })).toHaveCount(0);
  await expect(page.locator(".page-hero")).toHaveCount(0);
  await expect(page.locator(".account-shortcut h3")).toHaveText(["Orders", "Prescriptions", "Wishlist"]);
  await expect(page.locator(".account-shortcut-action")).toHaveText(["Track", "Manage", "Saved"]);
  await expect(page.locator(".account-shortcut p")).toHaveCount(0);
  for (const card of await page.locator(".account-shortcut").all()) {
    const sizes = await card.evaluate(element => [
      parseFloat(getComputedStyle(element.querySelector("h3")!).fontSize),
      parseFloat(getComputedStyle(element.querySelector(".account-shortcut-action")!).fontSize),
    ]);
    expect(sizes[0]).toBeGreaterThan(sizes[1]);
  }
  await page.reload();
  await expect(page.locator(".account-welcome h2")).toHaveText(`Welcome, ${name}`);
  await page.goto("/shop");
  const greeting = page.getByRole("link", { name: "Profile for Ananya", exact: true });
  await expect(greeting).toBeVisible();
  await expect(greeting.locator(".header-account-name")).toHaveText("Ananya");
  await expect(greeting.locator(".header-account-avatar")).toHaveText("AC");
  const colour = await greeting.locator(".header-account-avatar").evaluate(element => getComputedStyle(element).backgroundColor);
  await page.reload();
  await expect(greeting.locator(".header-account-avatar")).toHaveCSS("background-color", colour);
  await greeting.click();
  await page.waitForURL("**/account");
  await expect(page.locator(".header").getByRole("button", { name: "Sign out", exact: true })).toHaveCount(0);
  const menu = page.getByRole("button", { name: "Open menu", exact: true });
  if (await menu.isVisible()) {
    await menu.click();
    await expect(page.getByRole("dialog", { name: "Navigation" }).getByRole("button", { name: "Sign out", exact: true })).toHaveCount(0);
    await page.getByRole("button", { name: "Close menu", exact: true }).click();
  }
  const signOut = page.locator(".account-sign-out").getByRole("button", { name: "Sign out", exact: true });
  await expect(signOut).toHaveCSS("background-color", "rgb(169, 52, 52)");
  expect(await page.locator(".account-sign-out").evaluate(element => element.previousElementSibling?.textContent)).toContain("Stock alerts");
  let logoutRequests = 0;
  page.on("request", request => { if (request.url().endsWith("/auth/logout/")) logoutRequests++; });
  await signOut.click();
  const dialog = page.getByRole("dialog", { name: "Are you sure you want to leave?" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Cancel", exact: true })).toBeFocused();
  await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect(logoutRequests).toBe(0);
  await expect(signOut).toBeFocused();
  await signOut.click();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  expect(logoutRequests).toBe(0);
  await signOut.click();
  await dialog.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/$/);
  expect(logoutRequests).toBe(1);
  expect((await (await page.request.get("/backend/auth/session/")).json()).authenticated).toBe(false);
});

test("legacy accounts and long names remain usable at narrow widths", async ({ page }) => {
  const state = await mockAccount(page);
  state.session.user!.first_name = "";
  state.session.user!.last_name = "";
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.locator(".account-welcome h2")).toHaveText("Welcome, Customer");
  await expect(page.locator(".header-account-name")).toHaveText("Customer");
  await expect(page.locator(".header-account-avatar svg")).toBeVisible();
  state.session.user!.first_name = "A".repeat(150);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.locator(".account-welcome h2")).toHaveText(`Welcome, ${"A".repeat(150)}`);
  await expect(page.locator(".header-account-avatar")).toHaveText("A");
  for (const width of [320, 390, 768, 1024, 1280, 1440]) {
    await page.setViewportSize({ width, height: 844 });
    const link = page.locator(".header-account-link");
    await expect(link).toBeVisible();
    const bounds = await link.boundingBox();
    expect(bounds!.x).toBeGreaterThanOrEqual(0);
    expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
});

test("failed logout stays in the profile and permits retry", async ({ page }) => {
  await mockAccount(page);
  let attempts = 0;
  await page.route("**/backend/auth/logout/", route => {
    attempts++;
    return attempts === 1
      ? route.fulfill({ status: 503, json: { ok: false, error: { code: "unavailable", message: "Could not sign out. Please try again." } } })
      : route.fulfill({ json: { ok: true } });
  });
  await page.locator(".account-sign-out button").click();
  const dialog = page.getByRole("dialog", { name: "Are you sure you want to leave?" });
  await dialog.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(dialog.getByRole("alert")).toContainText("Could not sign out");
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.locator(".account-welcome")).toContainText("First Customer");
  await dialog.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/$/);
  expect(attempts).toBe(2);
});
