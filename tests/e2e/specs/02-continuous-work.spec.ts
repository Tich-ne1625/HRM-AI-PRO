import { expect, test } from "@playwright/test";
import { attachErrorGuards, demoLogin, switchDemoRole } from "./helpers";

test.describe("Stage 3 E2E - Continuous Work Management & Check-in", () => {
  test("employee inspects continuous plan, KPI measurements, and updates check-in preparation", async ({
    page,
  }) => {
    const guards = attachErrorGuards(page);

    await demoLogin(page, {
      roleLabel: "Nhân viên",
      accountEmail: "an.demo@example.com",
      expectedEmail: "an.demo@example.com",
    });

    await page.goto("/work-management");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Công việc của tôi");

    // 1. Work items tab
    await expect(page.locator(".work-cards")).toContainText("Tối ưu truy vấn báo cáo hiệu suất");

    // 2. Continuous Plan & Goals tab
    await page.getByRole("button", { name: "Kế hoạch & mục tiêu" }).click();
    await expect(page.getByRole("heading", { name: "Kế hoạch cá nhân" })).toBeVisible();
    await page.getByRole("button", { name: "Xem kế hoạch" }).first().click();

    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText("Hạng mục hoàn thành đạt QA");
    await expect(dialog).toContainText("Đã xác nhận đúng phiên bản");
    await dialog.getByRole("button", { name: /Đóng/i }).first().click();
    await expect(dialog).toBeHidden();

    // 3. KPI Measurements tab (ensure Q4-2026 plan is selected)
    await page.getByRole("button", { name: "Số đo KPI" }).click();
    await expect(page.getByRole("heading", { name: "Số đo KPI có nguồn" })).toBeVisible();
    const planSelect = page.locator("#progress-plan");
    await expect(planSelect).toBeVisible();
    const q4Value = await planSelect
      .locator("option", { hasText: /Q4-2026/i })
      .first()
      .getAttribute("value");
    if (q4Value) {
      await planSelect.selectOption(q4Value);
    }
    await expect(page.locator(".work-cards")).toContainText("Hạng mục hoàn thành đạt QA");
    await page
      .locator(".work-card", { hasText: "Hạng mục hoàn thành đạt QA" })
      .first()
      .getByRole("button", { name: "Xem các nguồn số đo" })
      .click();
    await expect(page.getByRole("dialog")).toContainText("TECH-AN-01");
    await page.getByRole("dialog").getByRole("button", { name: /Đóng/i }).first().click();

    // 4. Check-in tab & Preparation workflow
    await page.getByRole("button", { name: "Check-in" }).click();
    await expect(page.locator(".work-cards")).toContainText("Check-in 1-1 tuần này");
    await page.getByRole("button", { name: "Mở check-in" }).first().click();

    const checkinDialog = page.getByRole("dialog");
    await expect(checkinDialog).toContainText("Phần chuẩn bị của tôi");
    const prepTextarea = checkinDialog.locator("textarea").first();
    await expect(prepTextarea).toBeVisible();
    if (await prepTextarea.isEditable()) {
      await prepTextarea.fill(
        "Đã hoàn tất tối ưu truy vấn và chuẩn bị bằng chứng test SSE để thảo luận."
      );
      await checkinDialog.getByRole("button", { name: "Xem lại phần chuẩn bị" }).click();
      await checkinDialog.getByRole("button", { name: "Xác nhận lưu phần chuẩn bị" }).click();
      await expect(
        checkinDialog.getByRole("button", { name: "Xác nhận lưu phần chuẩn bị" })
      ).toBeHidden();
    } else {
      await expect(prepTextarea).toHaveValue(/SSE|ưu tiên/i);
    }
    await checkinDialog.getByRole("button", { name: /Đóng/i }).first().click();

    // 5. Manager views team coordination & pending measurement
    await switchDemoRole(page, {
      displayNamePattern: /Nguyễn Lan/i,
      expectedEmail: "manager.demo@example.com",
    });
    await page.goto("/work-management?tab=measurements");
    await expect(page.getByRole("heading", { name: "Số đo KPI có nguồn" })).toBeVisible();
    await expect(page.locator("#progress-plan")).toBeVisible();

    guards.assertClean();
  });
});
