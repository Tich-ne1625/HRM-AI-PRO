import { beforeEach, describe, expect, it, vi } from "vitest";
import { ingestionApi, intelligenceApi } from "../api";

const mockApiFetch = vi.hoisted(() => vi.fn());

vi.mock("../../../lib/api-client", () => ({
  apiFetch: mockApiFetch,
}));

beforeEach(() => {
  mockApiFetch.mockReset().mockResolvedValue({});
});

describe("intelligenceApi", () => {
  it("calls risk endpoint with and without cycle_id", async () => {
    await intelligenceApi.risk();
    expect(mockApiFetch).toHaveBeenCalledWith("/api/v1/intelligence/risk");

    await intelligenceApi.risk("cycle 1");
    expect(mockApiFetch).toHaveBeenCalledWith("/api/v1/intelligence/risk?cycle_id=cycle%201");
  });

  it("calls mlMetrics endpoint with and without cycle_id", async () => {
    await intelligenceApi.mlMetrics();
    expect(mockApiFetch).toHaveBeenCalledWith("/api/v1/intelligence/ml/metrics");

    await intelligenceApi.mlMetrics("c-2");
    expect(mockApiFetch).toHaveBeenCalledWith("/api/v1/intelligence/ml/metrics?cycle_id=c-2");
  });

  it("posts to rag/reindex and rag/query with JSON payloads", async () => {
    await intelligenceApi.reindexRag({ cycle_id: "c1" });
    expect(mockApiFetch).toHaveBeenCalledWith("/api/v1/intelligence/rag/reindex", {
      method: "POST",
      body: JSON.stringify({ cycle_id: "c1" }),
    });

    await intelligenceApi.reindexRag();
    expect(mockApiFetch).toHaveBeenCalledWith("/api/v1/intelligence/rag/reindex", {
      method: "POST",
      body: JSON.stringify({}),
    });

    await intelligenceApi.queryRag({ query: "tiến độ", cycle_id: "c1", limit: 5 });
    expect(mockApiFetch).toHaveBeenCalledWith("/api/v1/intelligence/rag/query", {
      method: "POST",
      body: JSON.stringify({ query: "tiến độ", cycle_id: "c1", limit: 5 }),
    });
  });
});

describe("ingestionApi", () => {
  it("lists ingestion events with pagination query params", async () => {
    await ingestionApi.events(2, 15);
    expect(mockApiFetch).toHaveBeenCalledWith("/api/v1/ingestion/events?page=2&page_size=15");
  });

  it("posts simulateSync JSON payload", async () => {
    await ingestionApi.simulateSync({ include_anomaly: false, idempotency_key: "sim-1" });
    expect(mockApiFetch).toHaveBeenCalledWith("/api/v1/ingestion/simulate-sync", {
      method: "POST",
      body: JSON.stringify({ include_anomaly: false, idempotency_key: "sim-1" }),
    });
  });

  it("uploads FormData for CSV/XLSX batchUpload with optional idempotency key", async () => {
    const file = new File(["employee_code,kpi_code,period_date,value\n"], "kpi.csv", {
      type: "text/csv",
    });
    await ingestionApi.batchUpload(file, "  idem-123  ");
    const call = mockApiFetch.mock.calls[0]!;
    expect(call[0]).toBe("/api/v1/ingestion/batch-upload");
    expect(call[1].method).toBe("POST");
    const body = call[1].body as FormData;
    expect(body).toBeInstanceOf(FormData);
    expect(body.get("idempotency_key")).toBe("idem-123");
    expect((body.get("file") as File).name).toBe("kpi.csv");

    await ingestionApi.batchUpload(file, "   ");
    const secondBody = mockApiFetch.mock.calls[1]![1].body as FormData;
    expect(secondBody.get("idempotency_key")).toBeNull();
  });
});
