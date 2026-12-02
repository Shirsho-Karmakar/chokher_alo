import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

const clientId = "11801880840478663699";
const resultUrl = "https://user.phone.email/user_browserVerification123.json";
const widget = readFileSync(new URL("../../apps/accounts/templates/accounts/phone_email_widget.html", import.meta.url), "utf8")
  .replace("{{ client_id }}", clientId);

async function mockPhoneEmail(page: Page, options: { failScript?: boolean; failVerification?: boolean; forbidden?: boolean; popup?: boolean } = {}) {
  let starts = 0;
  const actions: string[] = [];
  const verifications: Record<string, string>[] = [];
  await page.route("**/backend/auth/phone/config/", route => route.fulfill({ json: { ok: true, phone_email_enabled: true } }));
  await page.route("**/phone-email/start/", route => {
    starts++;
    actions.push(new URLSearchParams(route.request().postData() || "").get("auth_action") || "auto");
    return route.fulfill({ json: { ok: true, attempt_token: `attempt-${starts}`, widget_url: "/test-phone-email-widget" } });
  });
  await page.route("**/test-phone-email-widget", route => route.fulfill({ contentType: "text/html", body: widget.replace("{{ button_label }}", actions.at(-1) === "login" ? "Log in with phone" : "Sign in with phone") }));
  await page.route("https://www.phone.email/sign_in_button_v1.js", route => {
    if (options.failScript) return route.abort();
    return route.fulfill({ contentType: "application/javascript", body: `
      const container = document.querySelector('.pe_signin_button');
      if (container.dataset.clientId !== '${clientId}') throw new Error('Wrong client ID');
      const button = document.createElement('button');
      const label = document.createElement('span');
      label.id = 'btn_ph_login_text';
      label.textContent = 'Sign in with phone';
      button.appendChild(label);
      button.onclick = () => ${options.popup ? `window.open('https://auth.phone.email/log-in', 'peLoginWindow')` : `phoneEmailListener({ user_json_url: '${resultUrl}' })`};
      window.addEventListener('message', event => {
        if (event.origin === 'https://auth.phone.email' && event.data?.flag_phone === '1') {
          phoneEmailListener({ user_json_url: event.data.user_json_url });
        }
      });
      container.appendChild(button);
    ` });
  });
  await page.route("**/phone-email/verify/", async route => {
    verifications.push(Object.fromEntries(new URLSearchParams(route.request().postData() || "")));
    if (options.forbidden) return route.fulfill({ status: 403, json: { ok: false, error: { code: "phone_login_not_allowed", message: "Staff accounts cannot use this login method." } } });
    if (options.failVerification) return route.fulfill({ status: 502, json: { ok: false, error: { code: "phone_email_unavailable", message: "Phone verification could not be checked. Please try again." } } });
    // Use the isolated smoke OTP to establish a real Django session after the
    // mocked provider callback. Provider verification itself has backend tests.
    const wholesale = route.request().url().includes("/wholesale/");
    const prefix = wholesale ? "/backend/wholesale/auth" : "/backend/auth";
    const action = actions.at(-1)!;
    const headers = { "X-CSRFToken": route.request().headers()["x-csrftoken"] };
    const sent = await page.request.post(`${prefix}/phone/request/`, {
      headers,
      form: { phone_number: wholesale ? "9876543212" : action === "signup" ? "98" + Date.now().toString().slice(-8) : "9876543211" },
    });
    const challenge = await sent.json();
    const verified = await page.request.post(`${prefix}/phone/verify/`, {
      headers,
      form: { challenge_id: challenge.challenge_id, code: challenge.development_otp, full_name: action === "signup" ? "Phone Customer" : "", auth_action: action },
    });
    return route.fulfill({ status: verified.status(), json: await verified.json() });
  });
  return { verifications, actions, get starts() { return starts; } };
}

test("Phone.Email registration creates a session and returns to checkout", async ({ page }) => {
  const mocked = await mockPhoneEmail(page);
  await page.goto("/signup?next=%2Fcheckout");
  await expect(page.getByLabel("Full name", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Continue", exact: true })).toHaveCount(0);
  await page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: "Sign in with phone" }).click();
  await page.waitForURL("**/checkout");
  expect(mocked.verifications).toEqual([{ attempt_token: "attempt-1", user_json_url: resultUrl }]);
  expect(mocked.actions).toEqual(["signup"]);
  const session = await (await page.request.get("/backend/auth/session/")).json();
  expect(session.account_mode).toBe("retail");
  expect(session.user.first_name).toBe("Phone");
  expect(session.user.last_name).toBe("Customer");
});

test("Phone.Email wholesale login retains the trade session", async ({ page }) => {
  const mocked = await mockPhoneEmail(page);
  await page.goto("/wholesale/login");
  await expect(page.getByLabel("Full name", { exact: true })).toHaveCount(0);
  await page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: "Sign in with phone" }).click();
  await page.waitForURL("**/wholesale/dashboard");
  expect(mocked.verifications).toHaveLength(1);
  expect((await (await page.request.get("/backend/auth/session/")).json()).account_mode).toBe("wholesale");
});

test("Phone.Email login uses the existing account without asking for its name", async ({ page }) => {
  const mocked = await mockPhoneEmail(page);
  await page.goto("/login?next=%2Faccount");
  await expect(page.getByRole("heading", { name: "Log in to your account" })).toBeVisible();
  await expect(page.getByLabel("Full name", { exact: true })).toHaveCount(0);
  await page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: "Log in with phone" }).click();
  await page.waitForURL("**/account");
  expect(mocked.actions).toEqual(["login"]);
  expect(mocked.verifications[0].full_name).toBeUndefined();
  await expect(page.locator(".account-welcome")).toContainText("Welcome, Test Customer");
});

test("customer access buttons and account prompts preserve the destination", async ({ page }) => {
  await mockPhoneEmail(page);
  await page.goto("/login?next=%2Fcheckout");
  await expect(page.locator(".auth-switch-prompt")).toHaveText("Not registered yet? Sign in.");
  await page.locator(".auth-switch-prompt").getByRole("link", { name: "Sign in." }).click();
  await expect(page).toHaveURL(/\/signup\?next=%2Fcheckout$/);
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
  await expect(page.getByLabel("Full name", { exact: true })).toHaveCount(0);
  await expect(page.locator(".auth-switch-prompt")).toHaveText("Already have an account? Log in.");
  await expect(page.getByRole("navigation", { name: "Customer access" }).getByRole("link", { name: "Sign in", exact: true })).toHaveAttribute("aria-current", "page");
  await page.locator(".auth-switch-prompt").getByRole("link", { name: "Log in." }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Fcheckout$/);
  await expect(page.getByRole("navigation", { name: "Customer access" }).getByRole("link", { name: "Log in", exact: true })).toHaveAttribute("aria-current", "page");
});

test("Phone.Email failure supports a fresh attempt and ignores forged window messages", async ({ page }) => {
  const mocked = await mockPhoneEmail(page, { failVerification: true });
  await page.goto("/wholesale/login");
  await expect(page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: "Sign in with phone" })).toBeVisible();
  await page.evaluate(url => window.postMessage({ type: "chokher-alo:phone-email", userJsonUrl: url }, window.location.origin), resultUrl);
  expect(mocked.verifications).toHaveLength(0);
  await page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: "Sign in with phone" }).click();
  await expect(page.getByRole("alert")).toContainText("Phone verification could not be checked");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: "Sign in with phone" })).toBeVisible();
  expect(mocked.starts).toBe(2);
});

test("Phone.Email script failure is recoverable", async ({ page }) => {
  await mockPhoneEmail(page, { failScript: true });
  await page.goto("/wholesale/login");
  await expect(page.getByRole("alert")).toContainText("Phone verification could not load");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
});

test("Phone.Email forbidden accounts show the reason without replaying the result", async ({ page }) => {
  const mocked = await mockPhoneEmail(page, { forbidden: true });
  await page.goto("/wholesale/login");
  await page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: "Sign in with phone" }).click();
  await expect(page.getByRole("alert")).toContainText("Staff accounts cannot use this login method");
  expect(mocked.verifications).toHaveLength(1);
});

test("Phone.Email registration opens immediately after switching from login", async ({ page }) => {
  const mocked = await mockPhoneEmail(page);
  await page.goto("/login");
  await expect(page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: "Log in with phone" })).toBeVisible();
  await page.getByRole("navigation", { name: "Customer access" }).getByRole("link", { name: "Sign in", exact: true }).click();
  await expect(page.getByLabel("Full name", { exact: true })).toHaveCount(0);
  await expect(page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: "Sign in with phone" })).toBeVisible();
  expect(mocked.actions).toEqual(["login", "signup"]);
  expect(mocked.starts).toBe(2);
});

for (const path of ["/login", "/signup"]) {
  test(`Phone.Email ${path} shows a clean placeholder while its script loads`, async ({ page }) => {
    await mockPhoneEmail(page);
    let release!: () => void;
    const pending = new Promise<void>(resolve => { release = resolve; });
    await page.route("https://www.phone.email/sign_in_button_v1.js", async route => {
      await pending;
      await route.fallback();
    });
    try {
      await page.goto(path, { waitUntil: "domcontentloaded" });
      await expect(page.getByRole("status")).toHaveText("Loading phone verification…");
      const frame = page.locator('iframe[title="Phone verification"]');
      await expect(frame).toHaveCSS("opacity", "0");
      await expect(frame).toHaveCSS("visibility", "hidden");
      await expect(frame).toHaveAttribute("aria-hidden", "true");
      // A message from the page itself cannot reveal an unfinished widget.
      await page.evaluate(() => window.postMessage({ type: "chokher-alo:phone-email-ready" }, window.location.origin));
      await expect(frame).toHaveCSS("opacity", "0");
      release();
      const label = path === "/login" ? "Log in with phone" : "Sign in with phone";
      await expect(page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: label })).toBeVisible();
      await expect(frame).toHaveCSS("opacity", "1");
      await expect(frame).toHaveCSS("visibility", "visible");
      await expect(frame).not.toHaveAttribute("inert");
      await expect(page.getByRole("status")).toHaveCount(0);
    } finally { release(); }
  });
}

test("Phone.Email hides partial button content until the provider finishes rendering", async ({ page }) => {
  await mockPhoneEmail(page);
  await page.route("https://www.phone.email/sign_in_button_v1.js", route => route.fulfill({ contentType: "application/javascript", body: `
    const container = document.querySelector('.pe_signin_button');
    container.innerHTML = '<button>Partial widget output</button>';
  ` }));
  await page.goto("/login");
  const iframe = page.locator('iframe[title="Phone verification"]');
  await expect(page.getByRole("status")).toHaveText("Loading phone verification…");
  await expect(iframe).toHaveCSS("opacity", "0");
  const widgetFrame = page.frameLocator('iframe[title="Phone verification"]');
  await expect(widgetFrame.locator("button")).toHaveText("Partial widget output");
  const content = await (await iframe.elementHandle())!.contentFrame();
  await content!.evaluate(() => {
    document.querySelector("button")!.innerHTML = '<span id="btn_ph_login_text">Sign in with phone</span>';
    document.querySelector<HTMLElement>(".pe_signin_button")!.style.visibility = "hidden";
  });
  await expect(iframe).toHaveCSS("opacity", "0");
  await content!.evaluate(() => { document.querySelector<HTMLElement>(".pe_signin_button")!.style.visibility = "visible"; });
  await expect(iframe).toHaveCSS("opacity", "1");
  await expect(widgetFrame.getByRole("button", { name: "Log in with phone" })).toBeVisible();
});

test("Phone.Email hides an invalid widget response and offers a fresh retry after timeout", async ({ page }) => {
  const mocked = await mockPhoneEmail(page);
  let invalid = true;
  await page.route("**/test-phone-email-widget", route => invalid
    ? route.fulfill({ status: 400, contentType: "application/json", body: '{"ok":false,"error":{"code":"phone_email_expired"}}' })
    : route.fallback());
  await page.clock.install();
  await page.goto("/signup");
  await expect(page.locator('iframe[title="Phone verification"]')).toHaveCSS("opacity", "0");
  await expect(page.getByRole("status")).toHaveText("Loading phone verification…");
  await page.clock.fastForward(15001);
  await expect(page.getByRole("alert")).toContainText("Phone verification is taking too long to load");
  await expect(page.locator('iframe[title="Phone verification"]')).toHaveCount(0);
  invalid = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.frameLocator('iframe[title="Phone verification"]').getByRole("button", { name: "Sign in with phone" })).toBeVisible();
  expect(mocked.starts).toBe(2);
});

for (const path of ['/login', '/signup']) {
  test(`Phone.Email ${path} native fallback completes verification when script popups are blocked`, async ({ page, context }) => {
    const mocked = await mockPhoneEmail(page, { popup: true });
    await page.addInitScript(() => {
      if (window !== window.top) window.open = () => null;
    });
    await context.route('https://auth.phone.email/log-in**', route => route.fulfill({ contentType: 'text/html', body: `<!doctype html><title>Phone verification test</title><script>
      if (!window.opener) throw new Error('The verification callback lost its opener');
      window.opener.postMessage({ flag_phone: '1', user_json_url: '${resultUrl}' }, 'http://127.0.0.1:8021');
    </script>` }));
    await page.goto(path);
    const frame = page.frameLocator('iframe[title="Phone verification"]');
    const label = path === '/login' ? 'Log in with phone' : 'Sign in with phone';
    await frame.getByRole('button', { name: label }).click();
    expect(mocked.verifications).toHaveLength(0);
    const link = frame.getByRole('link', { name: 'Open phone verification', exact: true });
    const url = new URL((await link.getAttribute('href'))!);
    expect(url.origin).toBe('https://auth.phone.email');
    expect(url.pathname).toBe('/log-in');
    expect(url.searchParams.get('client_id')).toBe(clientId);
    expect(url.searchParams.get('auth_type')).toBe('8');
    expect(url.searchParams.get('origin')).toBe('http://127.0.0.1:8021/test-phone-email-widget');
    await expect(link).toHaveAttribute('rel', 'opener');
    const opened = page.waitForEvent('popup');
    await link.click();
    const popup = await opened;
    await expect(page).toHaveURL(/\/account$/);
    expect(mocked.verifications).toEqual([{ attempt_token: 'attempt-1', user_json_url: resultUrl }]);
    expect((await (await page.request.get('/backend/auth/session/')).json()).authenticated).toBe(true);
    await popup.close();
  });
}
