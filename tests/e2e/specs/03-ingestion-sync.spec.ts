import { expect, test } from "@playwright/test";
import { attachErrorGuards, demoLogin, switchDemoRole } from "./helpers";

test.describe("Stage 3 E2E - Ingestion Sync & Z-Score Anomaly Detection", () => {
  test("HR runs Simulate Sync, uploads CSV batch with anomaly, and verifies events table + employee RBAC", async ({
    page,
  }) => {
    const guards = attachErrorGuards(page);

    // 1. Login as HR and open Ingestion tab in AI Hub
    await demoLogin(page, {
      roleLabel: "Nhân sự",
      expectedEmail: "hr.demo@example.com",
    });

    await page.goto("/ai-reports?tab=ingestion");
    await expect(page.getByRole("tab", { name: "Đồng bộ dữ liệu KPI" })).toHaveAttribute(
      "aria-selected",
      "true"
    );
    await expect(page.getByTestId("ingestion-panel")).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Đồng bộ dữ liệu KPI & Phát hiện bất thường" })
    ).toBeVisible();

    // 2. Run 1-click Simulate Sync with Z-score anomaly sample
    const anomalyCheckbox = page
      .getByTestId("simulate-sync-section")
      .locator('input[type="checkbox"]');
    await expect(anomalyCheckbox).toBeChecked();
    await page.getByTestId("simulate-sync-btn").click();

    const resultBanner = page.getByTestId("ingestion-result-banner");
    await expect(resultBanner).toBeVisible();
    await expect(resultBanner).toContainText("Demo Simulate Sync");
    await expect(resultBanner).toContainText(/PROCESSED|PARTIAL|REJECTED/);
    await expect(page.getByTestId("ingestion-events-table")).toBeVisible();

    // 3. Upload CSV batch with normal rows + extreme outlier to trigger Z-score alert
    const dateOffset = (daysAgo: number) =>
      new Date(Date.now() - daysAgo * 86_400_000).toISOString().slice(0, 10);
    const idempotencyKey = `e2e-csv-${Date.now()}`;
    const csvRows = [
      "employee_code,kpi_code,period_date,value",
      `NV-AN,KPI-DELIVERY,${dateOffset(0)},4`,
      `NV-AN,KPI-DELIVERY,${dateOffset(1)},5`,
      `NV-BINH,KPI-DELIVERY,${dateOffset(0)},4`,
      `NV-BINH,KPI-DELIVERY,${dateOffset(1)},5`,
      `NV-DUNG,KPI-DELIVERY,${dateOffset(0)},4`,
      `NV-DUNG,KPI-DELIVERY,${dateOffset(1)},5`,
      `NV-HA,KPI-DELIVERY,${dateOffset(0)},4`,
      `NV-HA,KPI-DELIVERY,${dateOffset(1)},5`,
      `NV-LINH,KPI-DELIVERY,${dateOffset(0)},4`,
      `NV-LINH,KPI-DELIVERY,${dateOffset(1)},5`,
      `NV-CHI,KPI-DELIVERY,${dateOffset(0)},4`,
      `NV-NAM,KPI-DELIVERY,${dateOffset(0)},50000`,
    ].join("\n");

    await page.locator("#ingestion-file-input").setInputFiles({
      name: "e2e-kpi-batch.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(csvRows, "utf-8"),
    });
    await page.locator("#ingestion-idem-input").fill(idempotencyKey);
    await page.getByTestId("batch-upload-btn").click();

    await expect(resultBanner).toContainText("CSV / XLSX Batch");
    await expect(page.getByTestId("ingestion-anomaly-alerts")).toBeVisible();
    await expect(page.getByTestId("ingestion-events-table")).toContainText(idempotencyKey);

    // 4. Verify EMPLOYEE cannot access Ingestion controls
    await switchDemoRole(page, {
      displayNamePattern: /Lê Minh An/i,
      expectedEmail: "an.demo@example.com",
    });
    await page.goto("/ai-reports");
    await expect(page.getByRole("tab", { name: "Đồng bộ dữ liệu KPI" })).toHaveCount(0);

    guards.assertClean();
  });
});
