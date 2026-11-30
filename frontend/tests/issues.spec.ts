import { test, expect, type Page } from "@playwright/test";

async function login(page: Page) {
  await page.goto("/login?next=/shop");
  await page.getByPlaceholder("+91 98765 43210").fill("+919876543211");
  const sent = page.waitForResponse(response => response.url().endsWith("/phone/request/") && response.status() === 201);
  await page.getByRole("button", { name: "Send OTP", exact: true }).click();
  const result = await (await sent).json();
  await page.getByPlaceholder("••••••").fill(result.development_otp);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForURL("**/shop");
}

test("#6 wishlist uses consistent SVG hearts and saved states", async ({ page }) => {
  await page.goto("/shop");
  const save = page.getByRole("button", { name: "Save to wishlist" }).first();
  await expect(save.locator("svg")).toHaveAttribute("viewBox", "0 0 24 24");
  await save.click();
  const saved = page.getByRole("button", { name: "Remove from wishlist" }).first();
  await expect(saved).toHaveAttribute("aria-pressed", "true");
  await expect(saved.locator(".wishlist-heart")).toHaveCSS("animation-name", "wishlist-heart-pop");
  await expect(saved.locator("svg")).toHaveAttribute("fill", "currentColor");
  await page.reload();
  await expect(page.getByRole("button", { name: "Remove from wishlist" })).toHaveCount(1);
  await page.getByRole("button", { name: "Remove from wishlist" }).click();
  await expect(page.getByRole("button", { name: "Save to wishlist" })).toHaveCount(2);
});

test("#5 ticker scrolls continuously left to right without hover pauses", async ({ page }) => {
  await page.goto("/shop");
  const banner = page.getByRole("region", { name: "Store announcements" });
  const track = banner.locator(".announcement-track");
  await expect(track).toHaveCSS("animation-iteration-count", "infinite");
  await expect(track).toHaveCSS("animation-play-state", "running");
  await banner.hover();
  await expect(track).toHaveCSS("animation-play-state", "running");
  const movement = await track.evaluate(element => {
    const animation = element.getAnimations()[0];
    animation.pause();
    animation.currentTime = 1000;
    const before = new DOMMatrix(getComputedStyle(element).transform).m41;
    animation.currentTime = 6000;
    const after = new DOMMatrix(getComputedStyle(element).transform).m41;
    return { before, after };
  });
  expect(movement.after).toBeGreaterThan(movement.before);
  const groups = banner.locator(".announcement-group");
  await expect(groups).toHaveCount(2);
  expect(await groups.nth(0).textContent()).toBe(await groups.nth(1).textContent());
  await expect(banner).toContainText("West Bengal");
  await expect(banner).toContainText("prescription");
});

test("#5 reduced motion displays all essential store details without scrolling", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/shop");
  const banner = page.getByRole("region", { name: "Store announcements" });
  await expect(banner.locator(".announcement-track")).toHaveCSS("animation-name", "none");
  await expect(banner.locator('.announcement-group[aria-hidden="true"]')).toBeHidden();
  await expect(banner.locator(".announcement-group").first()).toContainText("West Bengal");
});

test("#4 session updates across tabs without reloading and survives connection errors", async ({ page, context }) => {
  await page.goto("/shop");
  const account = page.locator(".header-actions a[href=\"/login\"], .header-account-link");
  await expect(account).toHaveAttribute("href", "/login");
  let navigations = 0;
  page.on("framenavigated", frame => { if (frame === page.mainFrame()) navigations++; });
  const other = await context.newPage();
  await login(other);
  await expect(account).toHaveClass(/signed-in/);
  await page.route("**/backend/auth/session/", route => route.abort());
  const failed = page.waitForEvent("requestfailed", request => request.url().endsWith("/auth/session/"));
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await failed;
  await expect(account).toHaveClass(/signed-in/);
  await page.unroute("**/backend/auth/session/");
  await other.goto("/account");
  await other.locator(".account-sign-out").getByRole("button", { name: "Sign out", exact: true }).click();
  await other.getByRole("dialog").getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(account).not.toHaveClass(/signed-in/);
  await expect(account).toHaveAttribute("href", "/login");
  expect(navigations).toBe(0);
  await other.close();
});

test("#3 product previews are present in server HTML and follow client navigation", async ({ page, request }) => {
  const catalogue = await (await request.get("/backend/catalogue/products/")).json();
  const product = catalogue.products[0];
  const response = await request.get(`/product/${product.sku}`);
  const html = await response.text();
  expect(html).toContain('property="og:title"');
  expect(html).toContain('name="twitter:image"');
  expect(html).toContain(product.name);
  await page.goto("/shop");
  await page.locator(".product-card-info").first().click();
  await expect(page.locator('meta[name="twitter:title"]')).toHaveAttribute("content", `${product.name} | Chokher Alo`);
  await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", /^http/);
});
