import { expect, type Page } from "@playwright/test";

export interface ErrorCollector {
  assertClean: () => void;
}

export function attachErrorGuards(page: Page): ErrorCollector {
  const pageErrors: string[] = [];
  const serverErrors: string[] = [];
  const consoleErrors: string[] = [];

  page.on("pageerror", (err) => {
    pageErrors.push(err.message);
  });

  page.on("response", (res) => {
    if (res.status() >= 500) {
      serverErrors.push(`${res.status()} ${res.url()}`);
    }
  });

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      const text = msg.text();
      // Initial unauthenticated /auth/me check on /login returns 401 by design.
      if (text.includes("status of 401")) {
        return;
      }
      consoleErrors.push(text);
    }
  });

  return {
    assertClean: () => {
      expect(pageErrors, `Uncaught page errors: ${pageErrors.join("; ")}`).toEqual([]);
      expect(serverErrors, `HTTP 5xx responses: ${serverErrors.join("; ")}`).toEqual([]);
      expect(consoleErrors, `Console errors: ${consoleErrors.join("; ")}`).toEqual([]);
    },
  };
}

export async function demoLogin(
  page: Page,
  options: { roleLabel: string; accountEmail?: string; expectedEmail: string }
): Promise<void> {
  await page.goto("/login");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  await page
    .locator(".demo-role-grid button")
    .filter({ hasText: options.roleLabel })
    .first()
    .click();

  if (options.accountEmail) {
    const select = page.locator("#demo-account");
    if (await select.isVisible()) {
      await select.selectOption(options.accountEmail);
    }
  }

  const quickBtn = page.getByRole("button", { name: /Vào nhanh/i });
  if (await quickBtn.isVisible()) {
    await quickBtn.click();
  } else {
    await page.locator("#password").fill("demo1234");
    await page.locator('button[type="submit"]').click();
  }

  await expect(page).toHaveURL(/\/dashboard/, { timeout: 15_000 });
  await expect(page.locator(".workspace-profile")).toContainText(options.expectedEmail);
}

export async function switchDemoRole(
  page: Page,
  options: { displayNamePattern: RegExp; expectedEmail: string }
): Promise<void> {
  const trigger = page.locator("button.demo-switcher-trigger");
  await expect(trigger).toBeVisible();
  await trigger.click();

  const menuItem = page.getByRole("menuitem", { name: options.displayNamePattern }).first();
  await expect(menuItem).toBeVisible();
  await menuItem.click();

  await expect(page).toHaveURL(/\/dashboard/, { timeout: 15_000 });
  await expect(page.locator(".workspace-profile")).toContainText(options.expectedEmail);
}
