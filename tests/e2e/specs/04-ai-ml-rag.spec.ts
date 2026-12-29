import { expect, test } from "@playwright/test";
import { attachErrorGuards, demoLogin, switchDemoRole } from "./helpers";

test.describe("Stage 3 E2E - ML Risk Prediction, Confusion Matrix & RBAC RAG", () => {
  test("manager inspects ML risk + confusion matrix + TEAM RAG citations, and employee sees SELF scope", async ({
    page,
  }) => {
    test.setTimeout(60_000);
    const guards = attachErrorGuards(page);

    // 1. Login as Manager Nguyễn Lan and verify compact Risk widget on Dashboard
    await demoLogin(page, {
      roleLabel: "Quản lý",
      accountEmail: "manager.demo@example.com",
      expectedEmail: "manager.demo@example.com",
    });

    const riskWidget = page.getByTestId("dashboard-risk-widget");
    await expect(riskWidget).toBeVisible();
    await expect(riskWidget).toContainText("Cảnh báo rủi ro KPI (ML)");
    await riskWidget.getByRole("link", { name: /Xem chi tiết rủi ro & ML/i }).click();
    await page.waitForURL("**/ai-reports?tab=risk");

    // 2. Verify RiskPanel cards, Top 3 Vietnamese factors, and Confusion Matrix
    const riskPanel = page.getByTestId("risk-panel");
    await expect(riskPanel).toBeVisible();
    await expect(page.getByTestId("risk-scope-badge")).toContainText("TEAM");
    await expect(page.getByTestId("risk-card").first()).toBeVisible();
    await expect(page.getByTestId("risk-score-pct").first()).toContainText("%");
    await expect(page.getByTestId("risk-level-badge").first()).toBeVisible();
    await expect(riskPanel).toContainText("Top 3 yếu tố giải thích");

    const metricsSection = page.getByTestId("ml-metrics-section");
    await expect(metricsSection).toBeVisible();
    await expect(metricsSection).toContainText("Chỉ số đánh giá mô hình ML (Confusion Matrix)");
    const matrix = page.getByTestId("ml-confusion-matrix");
    await expect(matrix).toContainText("TP:");
    await expect(matrix).toContainText("TN:");
    await expect(matrix).toContainText("FP:");
    await expect(matrix).toContainText("FN:");
    await expect(metricsSection).toContainText("Precision");
    await expect(metricsSection).toContainText("Recall");
    await expect(metricsSection).toContainText("F1-Score");

    // 3. Switch to RAG tab, reindex, query, and inspect citations
    await page.getByRole("tab", { name: "Hỏi đáp RAG có trích dẫn" }).click();
    const ragPanel = page.getByTestId("rag-panel");
    await expect(ragPanel).toBeVisible();
    await expect(page.getByTestId("rag-scope-badge")).toContainText("TEAM");

    await page.getByTestId("rag-reindex-btn").click();
    await expect(page.getByTestId("rag-reindex-status")).toContainText("Đã lập chỉ mục", {
      timeout: 30_000,
    });

    await page
      .locator("#rag-query-input")
      .fill("Những công việc nào đang bị vướng hoặc có nguy cơ chậm tiến độ?");
    await page.getByTestId("rag-submit-btn").click();

    const answerCard = page.getByTestId("rag-answer-card");
    await expect(answerCard).toBeVisible();
    await expect(page.getByTestId("rag-answer-text")).not.toBeEmpty();
    await expect(answerCard).toContainText("Phạm vi áp dụng: TEAM");
    await expect(page.getByTestId("rag-citations-list")).toBeVisible();
    await expect(page.getByTestId("rag-citation-link").first()).toBeVisible();

    // 4. Switch to EMPLOYEE Lê Minh An and verify SELF RBAC scope
    await switchDemoRole(page, {
      displayNamePattern: /Lê Minh An/i,
      expectedEmail: "an.demo@example.com",
    });

    await page.goto("/ai-reports?tab=rag");
    await expect(page.getByTestId("rag-scope-badge")).toContainText("SELF");
    await expect(page.getByTestId("rag-reindex-btn")).toHaveCount(0);

    await page
      .locator("#rag-query-input")
      .fill("Tổng hợp tiến độ check-in và công việc của tôi.");
    await page.getByTestId("rag-submit-btn").click();
    await expect(page.getByTestId("rag-answer-card")).toContainText("Phạm vi áp dụng: SELF");

    await page.getByRole("tab", { name: "Dự báo rủi ro KPI (ML)" }).click();
    await expect(page.getByTestId("risk-scope-badge")).toContainText("SELF");
    await expect(page.getByTestId("risk-card")).toHaveCount(1);

    guards.assertClean();
  });
});
