import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

const reportRoot = path.resolve(__dirname, "../../test-reports/e2e");

export default defineConfig({
  testDir: "./specs",
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 45_000,
  expect: {
    timeout: 10_000,
  },
  outputDir: path.join(reportRoot, "artifacts"),
  reporter: [
    ["list"],
    ["html", { outputFolder: path.join(reportRoot, "html"), open: "never" }],
    ["junit", { outputFile: path.join(reportRoot, "junit.xml") }],
  ],
  use: {
    baseURL: process.env.E2E_BASE_URL || "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    locale: "vi-VN",
    timezoneId: "Asia/Ho_Chi_Minh",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
