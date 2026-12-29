import { expect, test, type Page } from "@playwright/test";
import { attachErrorGuards, demoLogin, switchDemoRole } from "./helpers";

async function managerPublishIfNeeded(page: Page) {
  const report = page.locator(".settlement-report");
  const unlockBtn = report.getByRole("button", { name: "Demo: Mở khóa công bố ngay" });
  if (await unlockBtn.isVisible()) {
    await unlockBtn.click();
    await expect(unlockBtn).toBeHidden();
  }

  const previewPublishBtn = report.getByRole("button", { name: "Xem trước công bố" });
  if (await previewPublishBtn.isVisible()) {
    await report
      .locator("#settlement-reason")
      .fill("Đủ căn cứ số liệu KPI và phản hồi 360 đã xác minh trong kỳ Q4.");
    await expect(previewPublishBtn).toBeEnabled();
    await previewPublishBtn.click();
    await report.getByRole("button", { name: "Xác nhận công bố" }).click();
    await expect(report).toContainText("Đã công bố · chờ phản hồi");
  }
}

test.describe("Stage 3 E2E - Continuous Settlement Publish & Finalize", () => {
  test("manager unlocks and publishes settlement, then HR advances response due and finalizes", async ({
    page,
  }) => {
    const guards = attachErrorGuards(page);

    // 1. Login as Manager Nguyễn Lan
    await demoLogin(page, {
      roleLabel: "Quản lý",
      accountEmail: "manager.demo@example.com",
      expectedEmail: "manager.demo@example.com",
    });

    // 2. Open Q4-2026 active continuous cycle (opens in workspace Detail dialog)
    await page.goto("/review-cycles");
    const q4Link = page.getByRole("link", { name: /Q4-2026/i }).first();
    await expect(q4Link).toBeVisible();
    await q4Link.click();

    const cycleDialog = page.getByRole("dialog");
    await expect(cycleDialog).toBeVisible();
    await expect(cycleDialog).toContainText("Q4-2026");

    // 3. Navigate to Vũ Anh Dũng's settlement report
    const dungRow = cycleDialog.locator("tr", { hasText: "Vũ Anh Dũng" }).first();
    await expect(dungRow).toBeVisible();
    const settlementLink = dungRow.getByRole("link", { name: /Kết quả & giải trình/i });
    const settlementHref = await settlementLink.getAttribute("href");
    expect(settlementHref).toBeTruthy();
    await settlementLink.click();

    const report = page.locator(".settlement-report");
    await expect(report).toBeVisible();

    const alreadyFinalized = await report
      .getByText("HR đã chốt")
      .isVisible()
      .catch(() => false);

    if (alreadyFinalized) {
      await expect(report).toContainText("Hồ sơ đã khóa; chỉ đọc");
      guards.assertClean();
      return;
    }

    // 4. Manager unlocks publish window if needed & publishes
    await managerPublishIfNeeded(page);

    // 5. Close detail dialog by navigating to dashboard, then switch to HR
    await page.goto("/dashboard");
    await switchDemoRole(page, {
      displayNamePattern: /hr\.demo/i,
      expectedEmail: "hr.demo@example.com",
    });

    await page.goto(settlementHref!);
    await expect(report).toBeVisible();

    const advanceResponseBtn = report.getByRole("button", {
      name: "Demo: Qua hạn 72h để chốt ngay",
    });
    if (await advanceResponseBtn.isVisible()) {
      await advanceResponseBtn.click();
      await page.waitForTimeout(300);
    }

    // If advancing timeline shifted cutoff across a recent measurement and marked STALE,
    // manager republishes once so HR can finalize cleanly.
    const isStale = await report
      .getByText("Quản lý cần đối soát và công bố lại")
      .isVisible()
      .catch(() => false);
    if (isStale) {
      await switchDemoRole(page, {
        displayNamePattern: /Nguyễn Lan/i,
        expectedEmail: "manager.demo@example.com",
      });
      await page.goto(settlementHref!);
      await expect(report).toBeVisible();
      await managerPublishIfNeeded(page);

      await switchDemoRole(page, {
        displayNamePattern: /hr\.demo/i,
        expectedEmail: "hr.demo@example.com",
      });
      await page.goto(settlementHref!);
      await expect(report).toBeVisible();
      if (await advanceResponseBtn.isVisible()) {
        await advanceResponseBtn.click();
      }
    }

    await expect(report.getByRole("button", { name: "Kiểm tra để chốt hồ sơ" })).toBeVisible();
    await report
      .locator("#settlement-reason")
      .fill("HR đã kiểm tra đầy đủ căn cứ đối soát và chốt hồ sơ cuối kỳ Q4.");
    const optionalAck = report.locator('input[type="checkbox"]').first();
    if (await optionalAck.isVisible()) {
      await optionalAck.check();
    }
    await report.getByRole("button", { name: "Kiểm tra để chốt hồ sơ" }).click();
    await report.getByRole("button", { name: "Xác nhận chốt" }).click();

    await expect(report).toContainText("HR đã chốt");
    await expect(report).toContainText("Hồ sơ đã khóa; chỉ đọc");

    guards.assertClean();
  });
});
