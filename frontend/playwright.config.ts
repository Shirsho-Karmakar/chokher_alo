import { existsSync } from "node:fs";
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:8021",
    trace: "retain-on-failure",
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || (existsSync("/usr/bin/chromium") ? "/usr/bin/chromium" : undefined) },
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["iPhone 13"], defaultBrowserType: "chromium" } },
  ],
  webServer: {
    command: "../.venv/bin/python ../manage.py migrate --settings=config.settings.smoke --noinput && ../.venv/bin/python ../manage.py seed_storefront_smoke --settings=config.settings.smoke --with-admin && ../.venv/bin/python ../manage.py runserver 127.0.0.1:8021 --settings=config.settings.smoke --noreload",
    url: "http://127.0.0.1:8021/backend/auth/session/",
    reuseExistingServer: false,
  },
});
