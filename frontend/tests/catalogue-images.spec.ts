import { expect, test, type Locator, type Page } from "@playwright/test";
import type { ProductSummary } from "../lib/api-types";

async function expectLoaded(image: Locator) {
  await image.scrollIntoViewIfNeeded();
  await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.complete && element.naturalWidth > 0)).toBe(true);
}

async function login(page: Page) {
  await page.goto("/login?next=/account");
  await page.getByPlaceholder("+91 98765 43210").fill("+919876543211");
  const sent = page.waitForResponse(response => response.url().endsWith("/phone/request/") && response.status() === 201);
  await page.getByRole("button", { name: "Send OTP", exact: true }).click();
  const { development_otp } = await (await sent).json();
  await page.getByPlaceholder("••••••").fill(development_otp);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForURL("**/account");
}

async function catalogue(page: Page) {
  const response = await page.request.get("/backend/catalogue/products/");
  const data = await response.json();
  return data.products[0] as ProductSummary;
}

function results(products: ProductSummary[]) {
  return { ok: true, products, pagination: { page: 1, page_size: 24, total_pages: 1, total_items: products.length, has_next: false, has_previous: false } };
}

test("empty order tracking leads to usable product images after navigation, reload, and history", async ({ page }) => {
  const frame = await catalogue(page);
  const frames = ["Black frame", "Blue frame", "Round frame"].map((name, index) => ({
    ...frame, sku: `NO-PHOTO-${index}`, name, primary_image: null, supports_powered_lenses: false,
  }));
  const failedImages: string[] = [];
  page.on("response", response => { if (response.request().resourceType() === "image" && response.status() >= 400) failedImages.push(response.url()); });
  await page.route("**/backend/retail/orders/", route => route.fulfill({ json: { ok: true, orders: [] } }));
  await page.route("**/backend/catalogue/products/?*", route => route.fulfill({ json: results([...frames, frame]) }));

  await login(page);
  await page.getByRole("link").filter({ hasText: "Track" }).click();
  await expect(page.getByText("No orders yet.")).toBeVisible();
  await page.getByRole("link", { name: "Start shopping", exact: true }).click();
  await expect(page).toHaveURL(/\/shop$/);

  const check = async () => {
    const cards = page.locator(".product-card");
    await expect(cards).toHaveCount(4);
    for (let i = 0; i < frames.length; i++) {
      const placeholder = cards.nth(i).getByRole("img", { name: `${frames[i].name}: image unavailable` });
      await expect(placeholder).toBeAttached();
      await placeholder.scrollIntoViewIfNeeded();
      await expect(placeholder).toBeVisible();
      await expect(cards.nth(i)).toContainText("Image coming soon");
      await expect(cards.nth(i).getByRole("link", { name: `View ${frames[i].name}`, exact: true })).toHaveAttribute("href", `/product/${frames[i].sku}`);
    }
    await expectLoaded(cards.nth(3).locator("img"));
    expect(failedImages).toEqual([]);
  };
  await check();
  await page.goBack();
  await expect(page.getByText("No orders yet.")).toBeVisible();
  await page.goForward();
  await check();
  await page.reload();
  await check();
});

test("an unavailable photo shows a placeholder and recovers when a new image is supplied", async ({ page }) => {
  const frame = await catalogue(page);
  const broken = { ...frame, primary_image: { ...frame.primary_image!, url: "/backend/catalogue/images/99999999/" } };
  let requests = 0;
  await page.route("**/backend/catalogue/images/99999999/", route => {
    requests++;
    return route.fulfill({ status: 404, body: "Image unavailable" });
  });
  await page.route("**/backend/catalogue/products/?*", route => {
    const sorted = new URL(route.request().url()).searchParams.get("ordering") === "price_asc";
    return route.fulfill({ json: results([sorted ? frame : broken]) });
  });
  await page.goto("/shop");
  const card = page.locator(".product-card");
  await expect(card).toHaveCount(1);
  const placeholder = card.getByRole("img", { name: `${frame.name}: image unavailable` });
  await expect(placeholder).toBeAttached();
  await placeholder.scrollIntoViewIfNeeded();
  await expect(placeholder).toBeVisible();
  expect(requests).toBe(1);
  await page.getByRole("combobox", { name: "Sort catalogue" }).selectOption("price_asc");
  await expectLoaded(card.locator("img"));
  await expect(placeholder).toHaveCount(0);
  expect(requests).toBe(1);
});
