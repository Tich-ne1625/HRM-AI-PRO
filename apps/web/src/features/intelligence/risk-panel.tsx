"use client";

import { useQuery } from "@tanstack/react-query";
import { ActivityIcon, AlertCircleIcon, RefreshIcon } from "../../components/icons";
import { useAuth } from "../auth/auth-provider";
import Link from "../workspace/detail-link";
import {
  intelligenceApi,
  type RiskLevel,
  type RiskPredictionView,
  type ScopeApplied,
} from "./api";

const RISK_LABELS: Record<RiskLevel, { text: string; className: string }> = {
  HIGH: {
    text: "Cao (HIGH)",
    className: "bg-rose-100 text-rose-800 border border-rose-200",
  },
  MEDIUM: {
    text: "Trung bình (MEDIUM)",
    className: "bg-amber-100 text-amber-800 border border-amber-200",
  },
  LOW: {
    text: "Thấp (LOW)",
    className: "bg-emerald-100 text-emerald-800 border border-emerald-200",
  },
};

const SCOPE_LABELS: Record<ScopeApplied, string> = {
  SELF: "Phạm vi: Cá nhân (SELF)",
  TEAM: "Phạm vi: Nhóm quản lý (TEAM)",
  ALL: "Phạm vi: Toàn chu kỳ (ALL)",
};

function formatPercent(value: number): string {
  return `${Math.round(value * 100)}%`;
}

function formatMetricPct(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

function RiskBadge({ level }: { level: RiskLevel }) {
  const cfg = RISK_LABELS[level];
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-bold ${cfg.className}`}
      data-testid="risk-level-badge"
    >
      {cfg.text}
    </span>
  );
}

function RiskItemCard({ item }: { item: RiskPredictionView }) {
  const reasons =
    item.top_factors.length > 0
      ? item.top_factors.slice(0, 3).map((factor) => factor.reason_vi)
      : item.top_reasons_vi.slice(0, 3);

  return (
    <article
      className={`work-card ${item.risk_level === "HIGH" ? "work-blocked" : ""}`}
      data-testid="risk-card"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <small>
            {item.employee_code}
            {item.department_name ? ` · ${item.department_name}` : ""}
          </small>
          <h3>{item.employee_name}</h3>
        </div>
        <RiskBadge level={item.risk_level} />
      </div>

      <div className="metric-value">
        <span>Xác suất chậm KPI: </span>
        <strong data-testid="risk-score-pct">{formatPercent(item.risk_score)}</strong>
        <small>
          Tiến độ {formatPercent(item.features.progress_ratio)} · Thời gian đã qua{" "}
          {formatPercent(item.features.time_elapsed_ratio)} · Việc quá hạn{" "}
          {item.features.overdue_actions_count}
        </small>
      </div>

      {reasons.length > 0 && (
        <div className="mt-2">
          <strong className="text-xs uppercase tracking-wide text-slate-600">
            Top 3 yếu tố giải thích
          </strong>
          <ul className="mt-1 list-disc space-y-1 pl-4 text-sm text-slate-700">
            {reasons.map((reason, idx) => (
              <li key={`${item.id}-reason-${idx}`}>{reason}</li>
            ))}
          </ul>
        </div>
      )}
    </article>
  );
}

export function RiskPanel({
  cycleId,
  compact = false,
}: {
  cycleId?: string;
  compact?: boolean;
}) {
  const { user } = useAuth();
  const canView = !!user && ["HR", "MANAGER", "EMPLOYEE", "ADMIN"].includes(user.role);

  const riskQuery = useQuery({
    queryKey: ["intelligence", "risk", user?.id, user?.role, cycleId ?? ""],
    queryFn: () => intelligenceApi.risk(cycleId || null),
    enabled: canView,
  });

  const metricsQuery = useQuery({
    queryKey: ["intelligence", "ml-metrics", user?.id, user?.role, cycleId ?? ""],
    queryFn: () => intelligenceApi.mlMetrics(cycleId || null),
    enabled: canView && !compact,
  });

  if (!canView) {
    return null;
  }

  if (compact) {
    const items = riskQuery.data?.items ?? [];
    const highCount = items.filter((item) => item.risk_level === "HIGH").length;
    const mediumCount = items.filter((item) => item.risk_level === "MEDIUM").length;
    const topItems = items.slice(0, 3);

    return (
      <section
        className="inbox-card"
        data-testid="dashboard-risk-widget"
        aria-labelledby="dashboard-risk-title"
      >
        <div className="section-heading">
          <div>
            <h2 id="dashboard-risk-title" className="inline-flex items-center gap-2">
              <AlertCircleIcon size={18} />
              <span>Cảnh báo rủi ro KPI (ML)</span>
            </h2>
            {riskQuery.data && (
              <p className="help-text">
                {SCOPE_LABELS[riskQuery.data.scope_applied]} · Mô hình{" "}
                {riskQuery.data.model_version}
              </p>
            )}
          </div>
          <Link className="action-link" href="/ai-reports?tab=risk">
            Xem chi tiết rủi ro & ML →
          </Link>
        </div>

        {riskQuery.isPending && <p role="status">Đang tính dự báo rủi ro KPI…</p>}
        {riskQuery.isError && (
          <p className="help-text">Không tải được tóm tắt dự báo rủi ro KPI lúc này.</p>
        )}
        {riskQuery.data && (
          <>
            <div className="metric-grid">
              <div className="metric metric-warn">
                <span>Rủi ro cao (HIGH)</span>
                <strong>{highCount}</strong>
              </div>
              <div className="metric">
                <span>Rủi ro trung bình (MEDIUM)</span>
                <strong>{mediumCount}</strong>
              </div>
              <div className="metric metric-primary">
                <span>Tổng kế hoạch đánh giá</span>
                <strong>{items.length}</strong>
              </div>
            </div>

            {topItems.length === 0 ? (
              <p className="help-text">Chưa có kế hoạch hoạt động để dự báo rủi ro trong chu kỳ này.</p>
            ) : (
              <ul className="activity-list">
                {topItems.map((item) => (
                  <li key={item.id}>
                    <div>
                      <strong>
                        {item.employee_name} ({item.employee_code}) ·{" "}
                        {formatPercent(item.risk_score)}
                      </strong>
                      {item.top_reasons_vi[0] && (
                        <span className="help-text">{item.top_reasons_vi[0]}</span>
                      )}
                    </div>
                    <RiskBadge level={item.risk_level} />
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </section>
    );
  }

  const items = riskQuery.data?.items ?? [];
  const highCount = items.filter((item) => item.risk_level === "HIGH").length;
  const mediumCount = items.filter((item) => item.risk_level === "MEDIUM").length;
  const lowCount = items.filter((item) => item.risk_level === "LOW").length;

  return (
    <div className="space-y-6" data-testid="risk-panel">
      <section className="auth-card wide" aria-labelledby="risk-panel-title">
        <div className="section-heading">
          <div>
            <p className="eyebrow">HỌC MÁY CÓ GIẢI THÍCH (EXPLAINABLE ML)</p>
            <h2 id="risk-panel-title" className="inline-flex items-center gap-2">
              <ActivityIcon size={18} />
              <span>Dự báo rủi ro chậm KPI (ML)</span>
            </h2>
            <p>
              Ước lượng xác suất chậm KPI từ dữ liệu tiến độ liên tục và giải thích Top 3 yếu tố tác động.
            </p>
          </div>
          <div className="row-actions">
            {riskQuery.data && (
              <span className="badge active" data-testid="risk-scope-badge">
                {SCOPE_LABELS[riskQuery.data.scope_applied]}
              </span>
            )}
            <button
              type="button"
              className="secondary inline-flex items-center gap-1.5"
              data-testid="risk-refresh-btn"
              disabled={riskQuery.isFetching || metricsQuery.isFetching}
              onClick={() => {
                void riskQuery.refetch();
                void metricsQuery.refetch();
              }}
            >
              <RefreshIcon size={14} />
              <span>{riskQuery.isFetching ? "Đang cập nhật…" : "Làm mới dự báo"}</span>
            </button>
          </div>
        </div>

        {riskQuery.isPending && <p role="status">Đang chạy mô hình dự báo rủi ro…</p>}
        {riskQuery.isError && (
          <div className="feedback-error" role="alert">
            Không tải được dự báo rủi ro KPI. Vui lòng thử làm mới lại.
          </div>
        )}

        {riskQuery.data && (
          <>
            <div className="metric-grid">
              <div className="metric metric-warn">
                <span>Mức HIGH</span>
                <strong>{highCount}</strong>
              </div>
              <div className="metric">
                <span>Mức MEDIUM</span>
                <strong>{mediumCount}</strong>
              </div>
              <div className="metric metric-good">
                <span>Mức LOW</span>
                <strong>{lowCount}</strong>
              </div>
              <div className="metric metric-primary">
                <span>Phiên bản mô hình</span>
                <strong>{riskQuery.data.model_version}</strong>
                {riskQuery.data.cycle_name && <small>{riskQuery.data.cycle_name}</small>}
              </div>
            </div>

            {items.length === 0 ? (
              <div className="empty-state">
                <p>Chưa có kế hoạch KPI liên tục nào trong phạm vi quyền của bạn.</p>
              </div>
            ) : (
              <div className="work-cards" data-testid="risk-prediction-list">
                {items.map((item) => (
                  <RiskItemCard key={item.id} item={item} />
                ))}
              </div>
            )}
          </>
        )}
      </section>

      <section
        className="auth-card wide"
        data-testid="ml-metrics-section"
        aria-labelledby="ml-metrics-title"
      >
        <div className="section-heading">
          <div>
            <h3 id="ml-metrics-title">Chỉ số đánh giá mô hình ML (Confusion Matrix)</h3>
            <p className="help-text">
              Đánh giá kiểm định phân tầng (Stratified 80/20) trên dữ liệu lịch sử và tổng hợp.
            </p>
          </div>
          {metricsQuery.data && (
            <span className="badge">
              {metricsQuery.data.split_ratio} · {metricsQuery.data.sample_count} mẫu
            </span>
          )}
        </div>

        {metricsQuery.isPending && <p role="status">Đang tải chỉ số mô hình ML…</p>}
        {metricsQuery.isError && (
          <p role="alert">Không tải được bảng Confusion Matrix của mô hình ML.</p>
        )}

        {metricsQuery.data && (
          <>
            <div className="metric-grid">
              <div className="metric metric-primary">
                <span>Precision</span>
                <strong>{formatMetricPct(metricsQuery.data.precision)}</strong>
              </div>
              <div className="metric metric-primary">
                <span>Recall</span>
                <strong>{formatMetricPct(metricsQuery.data.recall)}</strong>
              </div>
              <div className="metric metric-good">
                <span>F1-Score</span>
                <strong>{formatMetricPct(metricsQuery.data.f1_score)}</strong>
              </div>
              <div className="metric">
                <span>Accuracy</span>
                <strong>{formatMetricPct(metricsQuery.data.accuracy)}</strong>
              </div>
            </div>

            <div className="table-scroll" tabIndex={0} role="region" aria-label="Ma trận nhầm lẫn ML">
              <table data-testid="ml-confusion-matrix">
                <caption>
                  Mẫu thực tế: {metricsQuery.data.live_sample_count} · Mẫu bổ sung huấn luyện:{" "}
                  {metricsQuery.data.synthetic_sample_count} · Phiên bản:{" "}
                  {metricsQuery.data.model_version}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Thực tế \ Dự đoán</th>
                    <th scope="col">Dự đoán: Đạt (0)</th>
                    <th scope="col">Dự đoán: Rủi ro (1)</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <th scope="row">Thực tế: Đạt (0)</th>
                    <td>
                      <strong>TN: {metricsQuery.data.tn}</strong>
                    </td>
                    <td>
                      <strong>FP: {metricsQuery.data.fp}</strong>
                    </td>
                  </tr>
                  <tr>
                    <th scope="row">Thực tế: Rủi ro (1)</th>
                    <td>
                      <strong>FN: {metricsQuery.data.fn}</strong>
                    </td>
                    <td>
                      <strong>TP: {metricsQuery.data.tp}</strong>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
