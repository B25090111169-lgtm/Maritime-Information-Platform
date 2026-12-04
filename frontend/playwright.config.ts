import { defineConfig, devices } from "@playwright/test";

// 浏览器回归：构建静态站（数据由 backend/app/export_static.py 导出）并预览。
const WEB_PORT = process.env.E2E_WEB_PORT ?? "4173";
const BASE_URL = `http://127.0.0.1:${WEB_PORT}`;
const CHROMIUM_EXECUTABLE = process.env.E2E_CHROMIUM_EXECUTABLE_PATH;

export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 30_000,
  expect: { timeout: 7_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
    ...(CHROMIUM_EXECUTABLE
      ? { launchOptions: { executablePath: CHROMIUM_EXECUTABLE } }
      : {}),
  },
  projects: [
    {
      name: "desktop-1440",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 1000 } },
    },
    {
      name: "mobile-390",
      use: { ...devices["Desktop Chrome"], viewport: { width: 390, height: 844 } },
      testMatch: /responsive\.spec\.ts/,
    },
  ],
  // 静态站：先导出数据并构建，再用 vite preview 托管 dist。
  webServer: {
    command: `npm run export-data && npm run build && npx vite preview --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
    url: BASE_URL,
    reuseExistingServer: false,
    timeout: 180_000,
  },
});
