// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RiskPanel } from "../risk-panel";

const mocks = vi.hoisted(() => ({
  user: { id: "u1", role: "HR" } as { id: string; role: string } | null,
  risk: vi.fn(),
  mlMetrics: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: mocks.user }),
}));

vi.mock("../api", () => ({
  intelligenceApi: {
    risk: mocks.risk,
    mlMetrics: mocks.mlMetrics,
  },
}));

const sampleRisk = {
  cycle_id: "c1",
  cycle_name: "Chu kỳ Q4/2026",
  model_version: "logreg-v1",
  scope_applied: "ALL" as const,
  generated_at: "2026-12-20T09:00:00Z",
  items: [
    {
      id: "r1",
      cycle_id: "c1",
      work_plan_id: "wp1",
      employee_id: "e1",
      employee_code: "NV-001",
      employee_name: "Nguyễn Văn An",
      department_name: "Kỹ thuật",
      risk_score: 0.84,
      risk_level: "HIGH" as const,
      top_factors: [
        {
          feature: "pace_gap",
          label_vi: "Chênh lệch tiến độ",
          value: -0.35,
          contribution: 1.4,
          direction: "INCREASES_RISK" as const,
          reason_vi: "Tiến độ hiện tại (35%) chậm hơn thời gian đã trôi qua (70%)",
        },
        {
          feature: "overdue_actions_count",
          label_vi: "Việc quá hạn",
          value: 3,
          contribution: 0.9,
          direction: "INCREASES_RISK" as const,
          reason_vi: "Có 3 hành động hỗ trợ hoặc công việc quá hạn",
        },
        {
          feature: "velocity_slope",
          label_vi: "Độ dốc vận tốc",
          value: -0.1,
          contribution: 0.5,
          direction: "INCREASES_RISK" as const,
          reason_vi: "Tốc độ hoàn thành gần đây có xu hướng giảm",
        },
      ],
      top_reasons_vi: [
        "Tiến độ hiện tại (35%) chậm hơn thời gian đã trôi qua (70%)",
        "Có 3 hành động hỗ trợ hoặc công việc quá hạn",
        "Tốc độ hoàn thành gần đây có xu hướng giảm",
      ],
      features: {
        progress_ratio: 0.35,
        time_elapsed_ratio: 0.7,
        pace_gap: -0.35,
        velocity_slope: -0.1,
        overdue_actions_count: 3,
        deadline_extension_count: 1,
      },
      model_version: "logreg-v1",
      predicted_at: "2026-12-20T09:00:00Z",
    },
    {
      id: "r2",
      cycle_id: "c1",
      work_plan_id: "wp2",
      employee_id: "e2",
      employee_code: "NV-002",
      employee_name: "Trần Thị Bình",
      department_name: null,
      risk_score: 0.18,
      risk_level: "LOW" as const,
      top_factors: [],
      top_reasons_vi: ["Tiến độ vượt kế hoạch thời gian"],
      features: {
        progress_ratio: 0.85,
        time_elapsed_ratio: 0.7,
        pace_gap: 0.15,
        velocity_slope: 0.08,
        overdue_actions_count: 0,
        deadline_extension_count: 0,
      },
      model_version: "logreg-v1",
      predicted_at: "2026-12-20T09:00:00Z",
    },
  ],
};

const sampleMetrics = {
  tp: 12,
  tn: 14,
  fp: 2,
  fn: 1,
  precision: 0.857,
  recall: 0.923,
  f1_score: 0.889,
  accuracy: 0.897,
  model_version: "logreg-v1",
  sample_count: 145,
  live_sample_count: 25,
  synthetic_sample_count: 120,
  split_ratio: "80/20 stratified",
};

function mount(props: { cycleId?: string; compact?: boolean } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <RiskPanel {...props} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.user = { id: "u1", role: "HR" };
  mocks.risk.mockResolvedValue(sampleRisk);
  mocks.mlMetrics.mockResolvedValue(sampleMetrics);
});

describe("RiskPanel", () => {
  it("renders KPI risk cards, top 3 Vietnamese factors, and ML Confusion Matrix", async () => {
    const user = userEvent.setup();
    mount({ cycleId: "c1" });

    await screen.findByText("Nguyễn Văn An");
    expect(screen.getByTestId("risk-scope-badge").textContent).toContain("ALL");
    expect(screen.getByText("84%")).toBeTruthy();
    expect(screen.getByText("Cao (HIGH)")).toBeTruthy();
    expect(screen.getByText("Thấp (LOW)")).toBeTruthy();
    expect(
      screen.getByText("Tiến độ hiện tại (35%) chậm hơn thời gian đã trôi qua (70%)"),
    ).toBeTruthy();
    expect(screen.getByText("Có 3 hành động hỗ trợ hoặc công việc quá hạn")).toBeTruthy();

    await screen.findByTestId("ml-confusion-matrix");
    expect(screen.getByText("TP: 12")).toBeTruthy();
    expect(screen.getByText("TN: 14")).toBeTruthy();
    expect(screen.getByText("FP: 2")).toBeTruthy();
    expect(screen.getByText("FN: 1")).toBeTruthy();
    expect(screen.getByText("85.7%")).toBeTruthy();
    expect(screen.getByText("92.3%")).toBeTruthy();
    expect(screen.getByText("88.9%")).toBeTruthy();

    await user.click(screen.getByTestId("risk-refresh-btn"));
    await waitFor(() => expect(mocks.risk).toHaveBeenCalledTimes(2));
    expect(mocks.mlMetrics).toHaveBeenCalledTimes(2);
  });

  it("renders compact dashboard widget without fetching ML metrics", async () => {
    mount({ compact: true });
    await screen.findByTestId("dashboard-risk-widget");
    await screen.findByText(/Nguyễn Văn An \(NV-001\) · 84%/);
    expect(mocks.mlMetrics).not.toHaveBeenCalled();
  });

  it("renders MEDIUM risk badge and compact error fallback cleanly", async () => {
    mocks.risk.mockResolvedValueOnce({
      ...sampleRisk,
      scope_applied: "TEAM" as const,
      items: [
        {
          ...sampleRisk.items[0]!,
          risk_score: 0.55,
          risk_level: "MEDIUM" as const,
          top_factors: [],
          top_reasons_vi: ["Tốc độ hoàn thành chậm nhẹ"],
        },
      ],
    });
    mount();
    await screen.findByText("Trung bình (MEDIUM)");
    expect(screen.getByTestId("risk-scope-badge").textContent).toContain("TEAM");

    mocks.risk.mockRejectedValueOnce(new Error("compact error"));
    mount({ compact: true });
    await screen.findByText("Không tải được tóm tắt dự báo rủi ro KPI lúc này.");
  });

  it("renders empty and error states cleanly", async () => {
    mocks.risk.mockResolvedValueOnce({ ...sampleRisk, items: [] });
    mount({ compact: true });
    await screen.findByText(/Chưa có kế hoạch hoạt động để dự báo rủi ro/);

    mocks.risk.mockRejectedValueOnce(new Error("fail"));
    mocks.mlMetrics.mockRejectedValueOnce(new Error("fail"));
    mount();
    const alerts = await screen.findAllByRole("alert");
    expect(alerts.length).toBeGreaterThanOrEqual(2);
  });

  it("renders nothing when user is absent", () => {
    mocks.user = null;
    const { container } = mount();
    expect(container.firstChild).toBeNull();
  });
});
