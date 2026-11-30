import { expect, test } from "@playwright/test";

// Exercise real browser opener isolation with a cross-origin payment frame.
// No Razorpay credentials, gateway calls, or payment outcomes are needed in CI.
for (const entry of ["/shop", "/login"]) {
  test(`a bank popup keeps its opener after client navigation from ${entry}`, async ({ page, context }) => {
    await context.route("https://checkout.example.test/frame", route => route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><button id="pay">Continue to bank</button><script>
        document.querySelector('#pay').onclick = () => {
          const bank = window.open('about:blank', 'bank-test', 'popup,width=600,height=600');
          bank.document.write('<p>Preparing bank page</p>');
          bank.document.close();
          bank.location.href = 'https://bank.example.test/confirmation';
        };
        document.body.dataset.ready = 'true';
      </script>`,
    }));
    await context.route("https://bank.example.test/confirmation", route => route.fulfill({
      contentType: "text/html",
      body: "<!doctype html><h1>Test bank confirmation</h1>",
    }));
    const response = await page.goto(entry);
    expect(response!.headers()["cross-origin-opener-policy"]).toBe("same-origin-allow-popups");
    await expect(page.getByRole("link", { name: "Account", exact: true })).toBeVisible();
    await expect(page.locator(".header-main .brand")).toBeVisible();
    // The document's opener policy remains in force across React navigation.
    const navigations: string[] = [];
    page.on("request", request => { if (request.isNavigationRequest() && request.frame() === page.mainFrame()) navigations.push(request.url()); });
    await page.locator(".header-main .brand").click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.locator(".hero-visual")).toBeVisible();
    expect(navigations).toEqual([]);
    await page.evaluate(() => {
      const frame = document.createElement("iframe");
      frame.title = "Test payment provider";
      frame.src = "https://checkout.example.test/frame";
      frame.style.cssText = "position:fixed;top:0;left:0;width:320px;height:120px;z-index:2147483647;border:0";
      document.body.prepend(frame);
    });
    await expect(page.frameLocator('iframe[title="Test payment provider"]').locator('body[data-ready="true"]')).toBeVisible();
    const opened = context.waitForEvent("page");
    await page.frameLocator('iframe[title="Test payment provider"]').getByRole("button", { name: "Continue to bank" }).click();
    const bank = await opened;
    try {
      await expect(bank).toHaveURL("https://bank.example.test/confirmation");
      await expect(bank.getByRole("heading", { name: "Test bank confirmation" })).toBeVisible();
      expect(await bank.evaluate(() => window.opener !== null)).toBe(true);
    } finally { await bank.close(); }
  });
}
