"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { AlertCircleIcon, RefreshIcon, UploadCloudIcon } from "../../components/icons";
import { useAuth } from "../auth/auth-provider";
import { Pagination } from "../organization/shared";
import {
  ingestionApi,
  type IngestionResultResponse,
  type IngestionSourceType,
  type IngestionStatus,
} from "./api";

const SOURCE_LABELS: Record<IngestionSourceType, string> = {
  github_webhook: "GitHub Webhook",
  csv_batch: "CSV / XLSX Batch",
  demo_sim: "Demo Simulate Sync",
};

const STATUS_BADGE: Record<IngestionStatus, string> = {
  PROCESSED: "badge active",
  PARTIAL: "badge bg-amber-100 text-amber-800",
  REJECTED: "badge bg-rose-100 text-rose-800",
};

export function IngestionPanel() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [file, setFile] = useState<File | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState("");
  const [includeAnomaly, setIncludeAnomaly] = useState(true);
  const [lastResult, setLastResult] = useState<IngestionResultResponse | null>(null);

  const canManageIngestion = !!user && ["HR", "MANAGER"].includes(user.role);

  const eventsQuery = useQuery({
    queryKey: ["ingestion", "events", user?.id, user?.role, page],
    queryFn: () => ingestionApi.events(page, 10),
    enabled: canManageIngestion,
  });

  const invalidateRelated = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["ingestion", "events"] }),
      queryClient.invalidateQueries({ queryKey: ["intelligence", "risk"] }),
      queryClient.invalidateQueries({ queryKey: ["intelligence", "ml-metrics"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
  };

  const simulateMutation = useMutation({
    mutationFn: () => ingestionApi.simulateSync({ include_anomaly: includeAnomaly }),
    onSuccess: async (res) => {
      setLastResult(res);
      await invalidateRelated();
    },
  });

  const uploadMutation = useMutation({
    mutationFn: (selectedFile: File) =>
      ingestionApi.batchUpload(selectedFile, idempotencyKey),
    onSuccess: async (res) => {
      setLastResult(res);
      setFile(null);
      setIdempotencyKey("");
      await invalidateRelated();
    },
  });

  if (!canManageIngestion) {
    return (
      <section className="auth-card wide" data-testid="ingestion-restricted">
        <h2>Đồng bộ dữ liệu KPI</h2>
        <p role="alert">Chỉ HR và Quản lý mới có quyền đồng bộ dữ liệu KPI.</p>
      </section>
    );
  }

  const handleUpload = (e: FormEvent) => {
    e.preventDefault();
    if (!file || uploadMutation.isPending) return;
    uploadMutation.mutate(file);
  };

  return (
    <div className="space-y-6" data-testid="ingestion-panel">
      <section className="auth-card wide" aria-labelledby="ingestion-panel-title">
        <div className="section-heading">
          <div>
            <p className="eyebrow">CÔNG NGHỆ SỐ · DATA INGESTION & Z-SCORE</p>
            <h2 id="ingestion-panel-title" className="inline-flex items-center gap-2">
              <UploadCloudIcon size={18} />
              <span>Đồng bộ dữ liệu KPI & Phát hiện bất thường</span>
            </h2>
            <p>
              Nạp dữ liệu KPI từ tệp CSV/XLSX hoặc chạy mô phỏng đồng bộ 1 chạm kèm kiểm tra ngoại lai Z-score (|z| &gt; 2.5).
            </p>
          </div>
          <button
            type="button"
            className="secondary inline-flex items-center gap-1.5"
            disabled={eventsQuery.isFetching}
            onClick={() => {
              void eventsQuery.refetch();
            }}
          >
            <RefreshIcon size={14} />
            <span>Tải lại lịch sử</span>
          </button>
        </div>

        {eventsQuery.data && (
          <div className="metric-grid">
            <div className="metric metric-primary">
              <span>Tổng sự kiện đồng bộ</span>
              <strong>{eventsQuery.data.total}</strong>
            </div>
            <div className="metric metric-good">
              <span>Bản ghi đã nạp</span>
              <strong>{eventsQuery.data.total_records_processed}</strong>
            </div>
            <div
              className={`metric ${eventsQuery.data.total_anomalies > 0 ? "metric-warn" : ""}`}
            >
              <span>Cảnh báo bất thường (Z-score)</span>
              <strong>{eventsQuery.data.total_anomalies}</strong>
            </div>
          </div>
        )}

        <div className="form-grid">
          <div className="inbox-card" data-testid="simulate-sync-section">
            <h3>Đồng bộ nhanh (Demo / Webhook Simulation)</h3>
            <p className="help-text">
              Phát sinh dữ liệu đo lường cho tối đa 5 kế hoạch đang hoạt động và tự động cập nhật tiến độ + rủi ro ML.
            </p>
            <label className="checkbox-label mt-3">
              <input
                type="checkbox"
                checked={includeAnomaly}
                onChange={(e) => setIncludeAnomaly(e.target.checked)}
              />
              <span>Bao gồm mẫu ngoại lai kiểm tra Z-score</span>
            </label>
            <div className="mt-4">
              <button
                type="button"
                data-testid="simulate-sync-btn"
                disabled={simulateMutation.isPending}
                onClick={() => simulateMutation.mutate()}
              >
                {simulateMutation.isPending ? "Đang đồng bộ…" : "Simulate Sync"}
              </button>
            </div>
          </div>

          <form
            className="inbox-card work-form mt-0 border-t-0 pt-4"
            data-testid="batch-upload-form"
            onSubmit={handleUpload}
          >
            <h3>Tải lên bảng dữ liệu CSV / XLSX</h3>
            <label htmlFor="ingestion-file-input">
              Tải lên tệp CSV hoặc XLSX
              <input
                id="ingestion-file-input"
                type="file"
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </label>
            <label htmlFor="ingestion-idem-input">
              Khóa chống trùng (tùy chọn)
              <input
                id="ingestion-idem-input"
                type="text"
                value={idempotencyKey}
                onChange={(e) => setIdempotencyKey(e.target.value)}
                placeholder="Ví dụ: batch-2026-12-w4"
              />
            </label>
            <div>
              <button
                type="submit"
                data-testid="batch-upload-btn"
                disabled={!file || uploadMutation.isPending}
              >
                {uploadMutation.isPending ? "Đang nạp dữ liệu…" : "Tải lên & Nạp dữ liệu"}
              </button>
            </div>
          </form>
        </div>

        {(simulateMutation.isError || uploadMutation.isError) && (
          <div className="feedback-error" role="alert">
            Không thể đồng bộ dữ liệu KPI. Hãy kiểm tra định dạng tệp hoặc kế hoạch đang hoạt động.
          </div>
        )}

        {lastResult && (
          <div className="inbox-card mt-4" data-testid="ingestion-result-banner" role="status">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <strong>
                Kết quả đồng bộ ({SOURCE_LABELS[lastResult.source_type]}) · Trạng thái:{" "}
                {lastResult.status}
              </strong>
              <span className={STATUS_BADGE[lastResult.status]}>{lastResult.status}</span>
            </div>
            <p className="mt-2 text-sm text-slate-700">
              Đã nạp: <strong>{lastResult.records_processed}</strong> bản ghi · Trùng lặp bỏ qua:{" "}
              <strong>{lastResult.duplicates_skipped}</strong> · Bất thường Z-score:{" "}
              <strong>{lastResult.anomalies_detected}</strong>
              {lastResult.duplicate ? " (Sự kiện lặp idempotent)" : ""}
            </p>
            {lastResult.error_summary && (
              <p className="help-text">{lastResult.error_summary}</p>
            )}

            {lastResult.anomalies.length > 0 && (
              <div className="work-warning mt-3" data-testid="ingestion-anomaly-alerts">
                <strong className="inline-flex items-center gap-1.5">
                  <AlertCircleIcon size={15} />
                  <span>Cảnh báo bất thường Z-score ({lastResult.anomalies.length})</span>
                </strong>
                <ul className="mt-1 list-disc pl-5 text-sm">
                  {lastResult.anomalies.map((item) => (
                    <li key={`${item.row_index}-${item.employee_code}-${item.kpi_code}`}>
                      Dòng {item.row_index} · {item.employee_code} · {item.kpi_code}: {item.reason}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {lastResult.rejected_rows.length > 0 && (
              <div className="feedback-error mt-3">
                <strong>Dòng bị từ chối ({lastResult.rejected_rows.length})</strong>
                <ul className="mt-1 list-disc pl-5 text-sm">
                  {lastResult.rejected_rows.map((row) => (
                    <li key={`${row.row_index}-${row.reason}`}>
                      Dòng {row.row_index} ({row.employee_code ?? "?"}/{row.kpi_code ?? "?"}):{" "}
                      {row.reason}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </section>

      <section className="auth-card wide" aria-labelledby="ingestion-history-title">
        <h3 id="ingestion-history-title">Lịch sử đồng bộ dữ liệu (ingestion_events)</h3>

        {eventsQuery.isPending && <p role="status">Đang tải lịch sử đồng bộ…</p>}
        {eventsQuery.isError && (
          <p role="alert">Không tải được lịch sử đồng bộ dữ liệu.</p>
        )}

        {eventsQuery.data && eventsQuery.data.items.length === 0 && (
          <div className="empty-state">
            <p>Chưa có sự kiện đồng bộ nào. Hãy bấm Simulate Sync hoặc tải lên tệp CSV/XLSX.</p>
          </div>
        )}

        {eventsQuery.data && eventsQuery.data.items.length > 0 && (
          <>
            <div className="table-scroll" tabIndex={0} role="region" aria-label="Bảng lịch sử đồng bộ">
              <table data-testid="ingestion-events-table">
                <thead>
                  <tr>
                    <th scope="col">Nguồn</th>
                    <th scope="col">Trạng thái</th>
                    <th scope="col">Bản ghi xử lý</th>
                    <th scope="col">Bất thường Z-score</th>
                    <th scope="col">Tóm tắt / Ghi chú</th>
                    <th scope="col">Thời gian</th>
                  </tr>
                </thead>
                <tbody>
                  {eventsQuery.data.items.map((item) => (
                    <tr key={item.id}>
                      <th scope="row">
                        {SOURCE_LABELS[item.source_type]}
                        <small className="block font-normal text-slate-500">
                          {item.idempotency_key}
                        </small>
                      </th>
                      <td>
                        <span className={STATUS_BADGE[item.status]}>{item.status}</span>
                      </td>
                      <td>{item.records_processed}</td>
                      <td>
                        {item.anomalies_detected > 0 ? (
                          <span className="badge bg-amber-100 text-amber-800">
                            {item.anomalies_detected} cảnh báo Z-score
                          </span>
                        ) : (
                          <span>0</span>
                        )}
                      </td>
                      <td>{item.error_summary ?? "Không có lỗi"}</td>
                      <td>
                        <time dateTime={item.created_at}>
                          {new Date(item.created_at).toLocaleString("vi-VN")}
                        </time>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              page={page}
              total={eventsQuery.data.total}
              size={eventsQuery.data.page_size}
              pending={eventsQuery.isFetching}
              onPage={setPage}
            />
          </>
        )}
      </section>
    </div>
  );
}
