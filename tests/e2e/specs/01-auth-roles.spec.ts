import { expect, test } from "@playwright/test";
import { attachErrorGuards, switchDemoRole } from "./helpers";

test.describe("Stage 3 E2E - Auth & 4-Role Navigation", () => {
  test("logs in with demo password as HR and switches across all 4 roles cleanly", async ({
    page,
  }) => {
    test.setTimeout(60_000);
    const guards = attachErrorGuards(page);

    // 1. Real password login on /login as HR
    await page.goto("/login");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("InsightHR", {
      timeout: 20_000,
    });
    await page.locator(".demo-role-grid button").filter({ hasText: "Nhân sự" }).first().click();
    await page.locator("#password").fill("demo1234");
    await page.locator('button[type="submit"]').click();

    await page.waitForURL("**/dashboard");
    await expect(page.locator(".workspace-profile")).toContainText("hr.demo@example.com");
    await expect(page.locator(".workspace-sidebar")).toContainText("Chu kỳ đánh giá");
    await expect(page.locator(".workspace-sidebar")).toContainText("Trung tâm AI & Cố vấn");

    // 2. Switch to MANAGER via DemoRoleSwitcher
    await switchDemoRole(page, {
      displayNamePattern: /Nguyễn Lan/i,
      expectedEmail: "manager.demo@example.com",
    });
    await expect(page.locator(".workspace-sidebar")).toContainText("Điều phối nhóm");
    await page.goto("/work-management");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Điều phối nhóm");

    // 3. Switch to EMPLOYEE via DemoRoleSwitcher
    await switchDemoRole(page, {
      displayNamePattern: /Lê Minh An/i,
      expectedEmail: "an.demo@example.com",
    });
    await expect(page.locator(".workspace-sidebar")).toContainText("Công việc của tôi");
    await page.goto("/work-management");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Công việc của tôi");

    // 4. Switch to ADMIN via DemoRoleSwitcher
    await switchDemoRole(page, {
      displayNamePattern: /admin\.demo/i,
      expectedEmail: "admin.demo@example.com",
    });
    await expect(page.locator(".workspace-sidebar")).toContainText("Quản lý tài khoản");
    await page.goto("/admin/users");
    await expect(page.locator("main")).toBeVisible();

    // Verify RBAC route guard on employee-only route for ADMIN
    await page.goto("/work-management");
    await expect(page.getByRole("heading", { level: 1 })).toContainText(
      "Trang không thuộc vai trò của bạn"
    );

    guards.assertClean();
  });
});
