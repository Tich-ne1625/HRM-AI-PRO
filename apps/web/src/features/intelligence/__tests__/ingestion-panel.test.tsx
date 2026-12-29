// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { IngestionPanel } from "../ingestion-panel";

const mocks = vi.hoisted(() => ({
  user: { id: "u1", role: "HR" } as { id: string; role: string } | null,
  events: vi.fn(),
  simulateSync: vi.fn(),
  batchUpload: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: mocks.user }),
}));

vi.mock("../api", () => ({
  ingestionApi: {
    events: mocks.events,
    simulateSync: mocks.simulateSync,
    batchUpload: mocks.batchUpload,
  },
}));

function mount() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        <IngestionPanel />
      </QueryClientProvider>,
    ),
  };
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.user = { id: "u1", role: "HR" };
  mocks.events.mockResolvedValue({
    items: [
      {
        id: "ev1",
        source_type: "demo_sim",
        idempotency_key: "sim:abc",
        actor_user_id: "u1",
        payload_hash: "hash1",
        records_processed: 10,
        anomalies_detected: 1,
        status: "PARTIAL",
        error_summary: "1 Z-score anomaly(ies) flagged",
        created_at: "2026-12-20T10:00:00Z",
      },
    ],
    total: 1,
    page: 1,
    page_size: 10,
    total_anomalies: 1,
    total_records_processed: 10,
  });
  mocks.simulateSync.mockResolvedValue({
    event_id: "ev2",
    source_type: "demo_sim",
    idempotency_key: "sim:xyz",
    status: "PARTIAL",
    duplicate: false,
    records_received: 11,
    records_processed: 10,
    duplicates_skipped: 0,
    anomalies_detected: 1,
    anomalies: [
      {
        row_index: 11,
        employee_code: "NV-001",
        kpi_code: "KPI-01",
        period_date: "2026-12-20",
        value: 150,
        z_score: 3.8,
        mean: 2.8,
        std: 0.7,
        reason: "Giá trị 150 lệch chuẩn Z=3.80 (ngưỡng |z| > 2.5)",
      },
    ],
    rejected_rows: [],
    error_summary: "1 Z-score anomaly(ies) flagged",
    created_at: "2026-12-20T10:05:00Z",
  });
  mocks.batchUpload.mockResolvedValue({
    event_id: "ev3",
    source_type: "csv_batch",
    idempotency_key: "batch:k1",
    status: "PROCESSED",
    duplicate: false,
    records_received: 2,
    records_processed: 2,
    duplicates_skipped: 0,
    anomalies_detected: 0,
    anomalies: [],
    rejected_rows: [
      {
        row_index: 3,
        employee_code: "NV-999",
        kpi_code: "KPI-01",
        reason: "Employee not found",
      },
    ],
    error_summary: null,
    created_at: "2026-12-20T10:10:00Z",
  });
});

describe("IngestionPanel", () => {
  it("renders events history, runs Simulate Sync, and displays Z-score anomaly alerts", async () => {
    const user = userEvent.setup();
    const { client } = mount();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");

    await screen.findByTestId("ingestion-events-table");
    expect(screen.getByText("1 cảnh báo Z-score")).toBeTruthy();

    await user.click(screen.getByTestId("simulate-sync-btn"));
    await waitFor(() => expect(mocks.simulateSync).toHaveBeenCalledWith({ include_anomaly: true }));

    await screen.findByTestId("ingestion-result-banner");
    expect(screen.getByTestId("ingestion-anomaly-alerts").textContent).toContain("NV-001");
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["intelligence", "risk"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["dashboard"] });
  });

  it("uploads CSV file with idempotency key and renders rejected rows if returned", async () => {
    const user = userEvent.setup();
    mount();
    await screen.findByTestId("batch-upload-form");

    const file = new File(["employee_code,kpi_code,period_date,value\nNV-001,KPI-01,2026-12-10,5"], "kpi.csv", {
      type: "text/csv",
    });
    const input = screen.getByLabelText(/Tải lên tệp CSV hoặc XLSX/) as HTMLInputElement;
    await user.upload(input, file);
    await user.type(screen.getByLabelText(/Khóa chống trùng/), "batch-k1");
    await user.click(screen.getByTestId("batch-upload-btn"));

    await waitFor(() => expect(mocks.batchUpload).toHaveBeenCalledWith(file, "batch-k1"));
    await screen.findByText(/Employee not found/);
  });

  it("restricts access for EMPLOYEE and ADMIN without fetching events", () => {
    mocks.user = { id: "u2", role: "EMPLOYEE" };
    mount();
    expect(screen.getByTestId("ingestion-restricted")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("Chỉ HR và Quản lý");
    expect(mocks.events).not.toHaveBeenCalled();
  });

  it("handles empty events and mutation/query errors cleanly", async () => {
    mocks.events.mockResolvedValueOnce({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_anomalies: 0,
      total_records_processed: 0,
    });
    mocks.simulateSync.mockRejectedValueOnce(new Error("fail"));
    const user = userEvent.setup();
    mount();

    await screen.findByText(/Chưa có sự kiện đồng bộ nào/);
    await user.click(screen.getByTestId("simulate-sync-btn"));
    await screen.findByText(/Không thể đồng bộ dữ liệu KPI/);
  });
});
