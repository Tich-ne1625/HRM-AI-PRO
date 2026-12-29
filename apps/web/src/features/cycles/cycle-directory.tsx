"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { useAuth } from "../auth/auth-provider";
import { Pagination } from "../organization/shared";
import { WorkspaceDialog } from "../workspace/dialog";
import Link from "../workspace/detail-link";
import { reviewApi, type Cycle } from "./api";
import { cycleStatus, ReviewAccess, ReviewError } from "./shared";

const cycleSchema = z
  .object({
    name: z.string().trim().min(1, "Nhập tên chu kỳ.").max(200),
    start_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Chọn ngày bắt đầu."),
    end_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Chọn ngày kết thúc."),
  })
  .refine((v) => v.start_date <= v.end_date, {
    message: "Ngày kết thúc phải từ ngày bắt đầu trở đi.",
    path: ["end_date"],
  });

export type CycleValues = z.infer<typeof cycleSchema> & {
  expected_version?: number;
  workflow_mode?: "LEGACY" | "CONTINUOUS";
  workflow_schedule?: Record<string, string>;
};

function addDaysLocal(dateStr: string, days: number, hour = "17:00"): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) return "";
  const [y, m, d] = dateStr.split("-").map(Number);
  const dt = new Date(y!, m! - 1, d! + days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${hour}`;
}

function toLocalInput(value?: string): string {
  if (!value) return "";
  const d = new Date(value);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export function CycleForm({
  initial,
  pending,
  onSave,
}: {
  initial?: Cycle;
  pending: boolean;
  onSave: (values: CycleValues) => void;
}) {
  const [version] = useState(initial?.version);
  const [mode, setMode] = useState<"LEGACY" | "CONTINUOUS">(
    initial?.workflow_mode ?? "CONTINUOUS",
  );
  const form = useForm<z.infer<typeof cycleSchema>>({
    resolver: zodResolver(cycleSchema),
    defaultValues: {
      name: initial?.name ?? "",
      start_date: initial?.start_date ?? "",
      end_date: initial?.end_date ?? "",
    },
  });
  const startWatch = useWatch({ control: form.control, name: "start_date" });
  const endWatch = useWatch({ control: form.control, name: "end_date" });

  const [customDates, setCustomDates] = useState<{
    acknowledgement_due_at?: string;
    input_cutoff_at?: string;
    verification_due_at?: string;
    response_due_at?: string;
  }>({});

  const scheduleDefaults = {
    acknowledgement_due_at:
      customDates.acknowledgement_due_at ??
      (initial?.workflow_schedule?.acknowledgement_due_at
        ? toLocalInput(initial.workflow_schedule.acknowledgement_due_at)
        : addDaysLocal(startWatch, -1, "17:00")),
    input_cutoff_at:
      customDates.input_cutoff_at ??
      (initial?.workflow_schedule?.input_cutoff_at
        ? toLocalInput(initial.workflow_schedule.input_cutoff_at)
        : addDaysLocal(endWatch, 1, "17:00")),
    verification_due_at:
      customDates.verification_due_at ??
      (initial?.workflow_schedule?.verification_due_at
        ? toLocalInput(initial.workflow_schedule.verification_due_at)
        : addDaysLocal(endWatch, 5, "17:00")),
    response_due_at:
      customDates.response_due_at ??
      (initial?.workflow_schedule?.response_due_at
        ? toLocalInput(initial.workflow_schedule.response_due_at)
        : addDaysLocal(endWatch, 10, "17:00")),
  };

  return (
    <form
      onSubmit={(event) => {
        const data = new FormData(event.currentTarget);
        void form.handleSubmit((values) => {
          const schedule =
            mode === "CONTINUOUS" && !initial?.workflow_schedule_frozen
              ? {
                  timezone: String(data.get("timezone") || "Asia/Ho_Chi_Minh"),
                  acknowledgement_due_at: new Date(
                    String(data.get("acknowledgement_due_at") || scheduleDefaults.acknowledgement_due_at),
                  ).toISOString(),
                  input_cutoff_at: new Date(
                    String(data.get("input_cutoff_at") || scheduleDefaults.input_cutoff_at),
                  ).toISOString(),
                  verification_due_at: new Date(
                    String(data.get("verification_due_at") || scheduleDefaults.verification_due_at),
                  ).toISOString(),
                  response_due_at: new Date(
                    String(data.get("response_due_at") || scheduleDefaults.response_due_at),
                  ).toISOString(),
                }
              : undefined;
          onSave({
            ...values,
            ...(version
              ? { expected_version: version }
              : mode === "CONTINUOUS"
                ? { workflow_mode: mode }
                : {}),
            ...(schedule ? { workflow_schedule: schedule } : {}),
          });
        })(event);
      }}
    >
      {!initial && (
        <>
          <label htmlFor="cycle-mode">Cách vận hành</label>
          <select
            id="cycle-mode"
            value={mode}
            onChange={(e) => setMode(e.target.value as "LEGACY" | "CONTINUOUS")}
          >
            <option value="CONTINUOUS">
              Quản lý theo tiến trình (Mặc định · Kế hoạch, Công việc, Số đo & AI)
            </option>
            <option value="LEGACY">Đánh giá nhanh (Chỉ nhập KPI & phản hồi cuối kỳ)</option>
          </select>
          <p className="help-text">Chế độ được giữ cố định sau khi tạo chu kỳ.</p>
        </>
      )}
      <label htmlFor="cycle-name">Tên chu kỳ</label>
      <input id="cycle-name" maxLength={200} {...form.register("name")} placeholder="VD: Đánh giá Quý 1 - 2027" />
      <div className="form-grid">
        <div>
          <label htmlFor="cycle-start">Ngày bắt đầu</label>
          <input
            id="cycle-start"
            type="date"
            readOnly={initial?.workflow_schedule_frozen}
            {...form.register("start_date")}
          />
        </div>
        <div>
          <label htmlFor="cycle-end">Ngày kết thúc</label>
          <input
            id="cycle-end"
            type="date"
            readOnly={initial?.workflow_schedule_frozen}
            {...form.register("end_date")}
          />
        </div>
      </div>
      {initial?.workflow_schedule_frozen && (
        <p className="help-text">
          Lịch đã được dùng để thống nhất kế hoạch. Chỉ đổi tên kỳ; mốc thời gian được giữ cố định.
        </p>
      )}
      {mode === "CONTINUOUS" && (
        <details className="work-card" open={!!initial}>
          <summary>Lịch điều phối tự động (có thể tùy chỉnh)</summary>
          <fieldset disabled={initial?.workflow_schedule_frozen}>
            <label htmlFor="workflow-zone">Múi giờ của kỳ</label>
            <input
              id="workflow-zone"
              name="timezone"
              defaultValue={initial?.workflow_schedule?.timezone ?? "Asia/Ho_Chi_Minh"}
              required
            />
            {(
              [
                ["acknowledgement_due_at", "Hạn xác nhận kế hoạch (trước ngày bắt đầu)"],
                ["input_cutoff_at", "Hạn nộp dữ liệu (sau ngày kết thúc)"],
                ["verification_due_at", "Hạn xác minh"],
                ["response_due_at", "Hạn giải trình"],
              ] as const
            ).map(([key, label]) => (
              <div key={key}>
                <label htmlFor={key}>{label}</label>
                <input
                  id={key}
                  name={key}
                  type="datetime-local"
                  required
                  value={scheduleDefaults[key]}
                  onChange={(e) => setCustomDates((prev) => ({ ...prev, [key]: e.target.value }))}
                />
              </div>
            ))}
            <p className="help-text">
              Các mốc được gợi ý tự động theo ngày bắt đầu/kết thúc. Bạn có thể tinh chỉnh lại nếu cần.
            </p>
          </fieldset>
        </details>
      )}
      {Object.entries(form.formState.errors).map(([key, error]) => (
        <p key={key} role="alert">
          {error.message}
        </p>
      ))}
      <button disabled={pending}>
        {pending ? "Đang lưu…" : initial ? "Lưu thông tin chu kỳ" : "Tạo chu kỳ nháp"}
      </button>
    </form>
  );
}

export function CycleDirectory() {
  return (
    <ReviewAccess>
      <Directory />
    </ReviewAccess>
  );
}

function Directory() {
  const { user } = useAuth();
  const cache = useQueryClient();
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [generation, setGeneration] = useState(0);
  const [creating, setCreating] = useState(false);

  const query = useQuery({
    queryKey: ["reviews", "cycles", page, q, status],
    queryFn: () => reviewApi.cycles({ page, q, status }),
  });
  const create = useMutation({
    mutationFn: (values: CycleValues) => reviewApi.saveCycle(null, values),
    onSuccess: () => {
      setGeneration((v) => v + 1);
      setCreating(false);
      void cache.invalidateQueries({ queryKey: ["reviews"] });
    },
  });

  return (
    <>
      <section className="auth-card wide">
        <p className="eyebrow">ĐÁNH GIÁ NHÂN SỰ</p>
        <div className="section-heading">
          <h1>Chu kỳ đánh giá</h1>
          {user?.role === "HR" && (
            <button
              onClick={() => {
                create.reset();
                setCreating(true);
              }}
            >
              Tạo chu kỳ mới
            </button>
          )}
        </div>
        <p>
          {user?.role === "HR"
            ? "Tạo và theo dõi đợt đánh giá. Mở một chu kỳ để quản lý người tham gia và hoàn tất kết quả."
            : "Chọn chu kỳ để mở KPI, phản hồi và kết quả trong phạm vi của bạn."}
        </p>
        <form
          className="filters"
          onSubmit={(e) => {
            e.preventDefault();
            const data = new FormData(e.currentTarget);
            setQ(String(data.get("q") ?? ""));
            setStatus(String(data.get("status") ?? ""));
            setPage(1);
          }}
        >
          <div>
            <label htmlFor="cycles-search">Tìm chu kỳ</label>
            <input id="cycles-search" name="q" maxLength={100} />
          </div>
          <div>
            <label htmlFor="cycles-status">Trạng thái chu kỳ</label>
            <select id="cycles-status" name="status">
              <option value="">Tất cả</option>
              {Object.entries(cycleStatus).map(([key, value]) => (
                <option key={key} value={key}>
                  {value}
                </option>
              ))}
            </select>
          </div>
          <button>Lọc</button>
        </form>
        {query.isPending && <p role="status">Đang tải chu kỳ…</p>}
        {query.isError && (
          <ReviewError
            error={query.error}
            reload={() => {
              void query.refetch();
            }}
          />
        )}
        {!query.isError && query.data && (
          <>
            <div
              className="table-scroll"
              tabIndex={0}
              role="region"
              aria-label="Chu kỳ đánh giá, có thể cuộn ngang"
            >
              <table>
                <caption>{query.data.total} chu kỳ trong phạm vi của bạn</caption>
                <thead>
                  <tr>
                    <th>Tên</th>
                    <th>Chế độ</th>
                    <th>Thời gian</th>
                    <th>Trạng thái</th>
                    <th>Người tham gia</th>
                  </tr>
                </thead>
                <tbody>
                  {query.data.items.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <Link href={`/review-cycles/${row.id}`}>{row.name}</Link>
                      </td>
                      <td>
                        <span className="badge">
                          {row.workflow_mode === "CONTINUOUS" ? "Theo tiến trình" : "Nhanh"}
                        </span>
                      </td>
                      <td>
                        {row.start_date} – {row.end_date}
                      </td>
                      <td>
                        <span className={`badge ${row.status === "ACTIVE" ? "active" : ""}`}>
                          {cycleStatus[row.status]}
                        </span>
                      </td>
                      <td>{row.participant_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!query.data.items.length && <p>Chưa có chu kỳ phù hợp trong phạm vi của bạn.</p>}
            <Pagination
              page={page}
              total={query.data.total}
              pending={query.isFetching}
              onPage={setPage}
            />
          </>
        )}
      </section>
      {creating && user?.role === "HR" && (
        <WorkspaceDialog title="Tạo chu kỳ mới" close={() => setCreating(false)}>
          <section className="auth-card">
            <CycleForm key={generation} pending={create.isPending} onSave={(v) => create.mutate(v)} />
            {create.isError && <ReviewError error={create.error} />}
          </section>
        </WorkspaceDialog>
      )}
    </>
  );
}
