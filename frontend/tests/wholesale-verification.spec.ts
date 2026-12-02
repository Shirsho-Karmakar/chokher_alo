import { expect, test, type Page } from "@playwright/test";

async function createPendingAccount(page: Page) {
  const phone = '989' + Date.now().toString().slice(-7);
  await page.goto('/wholesale/login?next=%2Fwholesale%2Fdashboard');
  await page.getByPlaceholder('+91 98765 43210').fill(phone);
  const sent = page.waitForResponse(response => response.url().endsWith('/phone/request/') && response.status() === 201);
  await page.getByRole('button', { name: 'Send OTP', exact: true }).click();
  const { development_otp } = await (await sent).json();
  await page.getByPlaceholder('••••••').fill(development_otp);
  await page.getByRole('button', { name: 'Continue', exact: true }).click();
  await expect(page).toHaveURL(/\/wholesale\/dashboard$/);
  await expect(page.getByRole('heading', { name: 'One call to get started.' })).toBeVisible();
  return '+91' + phone;
}

async function ownerLogin(page: Page) {
  await page.goto('/admin-dashboard');
  await page.getByLabel('Username:', { exact: true }).fill('browser-test-admin');
  await page.getByLabel('Password:', { exact: true }).fill('browser-test-password');
  await page.getByRole('button', { name: 'Log in', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Your business at a glance' })).toBeVisible();
}

test('owner can verify and unverify wholesale access for the registered login number', async ({ page, context }, testInfo) => {
  const phone = await createPendingAccount(page);
  await expect(page.locator('.wholesale-verification-number strong')).toHaveText(phone);
  await expect(page.getByRole('link', { name: 'Call 7001613061' })).toHaveAttribute('href', 'tel:+917001613061');
  await expect(page.getByRole('navigation', { name: 'Primary navigation' })).toHaveCount(0);
  await expect(page.locator('footer')).toHaveCount(0);
  await expect(page.getByRole('link', { name: /catalogue|cart|profile/i })).toHaveCount(0);
  await expect(page.getByText(/trade license|trade reference/i)).toHaveCount(0);
  await page.getByRole('button', { name: 'Check verification status' }).click();
  await expect(page.getByRole('status')).toContainText('still awaiting approval');
  for (const path of ['/shop', '/product/anything', '/wholesale/catalogue', '/wholesale/cart', '/wholesale/profile', '/wholesale/checkout', '/wholesale/orders', '/anything']) {
    const response = await page.request.get(path, { maxRedirects: 0 });
    expect(response.status()).toBe(302);
    expect(response.headers().location).toBe('/wholesale/dashboard');
  }
  for (const path of ['/backend/wholesale/catalogue/lenses/', '/backend/wholesale/profile/', '/backend/wholesale/cart/', '/backend/locations/addresses/']) {
    const response = await page.request.get(path);
    expect(response.status()).toBe(403);
    expect((await response.json()).error.code).toBe('wholesale_verification_required');
  }
  const serverDocument = await (await page.request.get('/wholesale/dashboard')).text();
  expect(serverDocument).toContain('Call 7001613061');
  expect(serverDocument).not.toContain('Primary navigation');
  await page.goto('/wholesale/catalogue');
  await expect(page).toHaveURL(/\/wholesale\/dashboard$/);
  await expect(page.getByRole('heading', { name: 'One call to get started.' })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('wholesale-verification-pending.png'), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);

  const owner = await context.newPage();
  await ownerLogin(owner);
  await owner.getByRole('navigation', { name: 'Dashboard' }).getByRole('link', { name: 'Wholesale accounts' }).click();
  await owner.getByLabel('Search phone or name').fill(phone.slice(3));
  await owner.getByRole('button', { name: 'Filter accounts' }).click();
  const row = owner.getByRole('row').filter({ hasText: phone });
  await expect(row).toContainText('Unverified');
  const verify = row.getByRole('button', { name: 'Verify wholesale account' });
  let posts = 0;
  owner.on('request', request => { if (request.method() === 'POST' && /\/wholesale\/\d+\/verify\//.test(request.url())) posts++; });
  owner.once('dialog', async dialog => {
    expect(dialog.type()).toBe('confirm');
    expect(dialog.message()).toContain(phone);
    await dialog.dismiss();
  });
  await verify.click();
  expect(posts).toBe(0);
  expect((await (await page.request.get('/backend/wholesale/status/')).json()).status).toBe('unverified');
  await owner.screenshot({ path: testInfo.outputPath('wholesale-approval-dashboard.png'), fullPage: true });
  expect(await owner.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
  owner.once('dialog', async dialog => { expect(dialog.message()).toContain(phone); await dialog.accept(); });
  await verify.click();
  await expect(owner.getByRole('status')).toContainText('Wholesale access verified for ' + phone);
  expect(posts).toBe(1);
  await page.getByRole('button', { name: 'Check verification status' }).evaluate(button => (button as HTMLButtonElement).click());
  await expect(page.getByRole('heading', { name: 'Wholesale workspace.' })).toBeVisible();
  await expect(page.locator('.wholesale-verification')).toHaveCount(0);
  await expect(page.locator('nav.nav a').filter({ hasText: 'Lens catalogue' })).toHaveAttribute('href', '/wholesale/catalogue');
  expect((await (await page.request.get('/backend/auth/session/')).json()).user.phone_number).toBe(phone);
  await page.goto('/wholesale/catalogue');
  await expect(page.getByRole('heading', { name: 'Trade lens boxes.' })).toBeVisible();
  await owner.getByLabel('Search phone or name').fill(phone.slice(3));
  await owner.getByLabel('Status', { exact: true }).selectOption('approved');
  await owner.getByRole('button', { name: 'Filter accounts' }).click();
  const verifiedRow = owner.getByRole('row').filter({ hasText: phone });
  const unverify = verifiedRow.getByRole('button', { name: 'Unverify wholesale account', exact: true });
  await expect(unverify).toBeVisible();
  let unverifyPosts = 0;
  owner.on('request', request => { if (request.method() === 'POST' && /\/wholesale\/\d+\/unverify\//.test(request.url())) unverifyPosts++; });
  owner.once('dialog', async dialog => {
    expect(dialog.type()).toBe('confirm');
    expect(dialog.message()).toContain(phone);
    expect(dialog.message()).toContain('remove wholesale access');
    await dialog.dismiss();
  });
  await unverify.click();
  expect(unverifyPosts).toBe(0);
  expect((await (await page.request.get('/backend/wholesale/status/')).json()).status).toBe('approved');
  await owner.screenshot({ path: testInfo.outputPath('wholesale-unverify-dashboard.png'), fullPage: true });
  expect(await owner.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
  owner.once('dialog', async dialog => { expect(dialog.message()).toContain(phone); await dialog.accept(); });
  await unverify.click();
  await expect(owner.getByRole('status')).toContainText('Wholesale verification removed for ' + phone);
  expect(unverifyPosts).toBe(1);
  const blocked = await page.request.get('/backend/wholesale/catalogue/lenses/');
  expect(blocked.status()).toBe(403);
  expect((await blocked.json()).error.code).toBe('wholesale_verification_required');
  const identity = (await (await page.request.get('/backend/auth/session/')).json());
  expect(identity.authenticated).toBe(true);
  expect(identity.wholesale.is_approved).toBe(false);
  expect(identity.user.phone_number).toBe(phone);
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(page.getByRole('heading', { name: 'One call to get started.' })).toBeVisible();
  await expect(page).toHaveURL(/\/wholesale\/dashboard$/);
  await expect(page.locator('nav.nav')).toHaveCount(0);
  const redirected = await page.request.get('/wholesale/catalogue', { maxRedirects: 0 });
  expect(redirected.status()).toBe(302);
  expect(redirected.headers().location).toBe('/wholesale/dashboard');
  await owner.close();
});

test('pending wholesale customer can sign out and return to the public storefront', async ({ page }) => {
  await createPendingAccount(page);
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page).toHaveURL(/\/wholesale\/login$/);
  expect((await (await page.request.get('/backend/auth/session/')).json()).authenticated).toBe(false);
  await page.goto('/shop');
  await expect(page.locator('.product-name')).toHaveCount(2);
});
