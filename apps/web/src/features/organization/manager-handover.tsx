"use client";

import { useContext, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "../workspace/detail-link";
import { DetailContext } from "../workspace/detail-context";
import type { Employee } from "./api";
import { handoverApi, type HandoverDraft, type HandoverReceipt, type HandoverSummary } from "./handover-api";
import { organizationError, Pagination } from "./shared";

const counts: Record<string, string> = {plans: "Kế hoạch tiếp nhận", work: "Công việc chuyển người nghiệm thu", open_work: "Công việc chưa xong", support: "Hỗ trợ đang mở", measurements: "Số đo giữ nguyên", goal_requests: "Đề nghị KPI dừng để gửi lại", deadline_requests: "Đề nghị gia hạn dừng để gửi lại", feedback: "Phiếu MANAGER chuyển phân công"};
const blockers: Record<string, string> = {active_legacy_cycle: "Kỳ LEGACY còn mở: xử lý xong trước khi bàn giao.", feedback_manager_mismatch: "Phiếu quản lý không khớp người đang bàn giao; HR cần đối chiếu phân công.", feedback_deadline_passed: "Phiếu quản lý còn mở đã hết hạn; cần xử lý ngoại lệ trước, không tự nới hạn.", feedback_receiver_already_assigned: "Người nhận đã có phiếu ở kỳ này; cần chọn hoặc xử lý phân công phù hợp.", work_reviewer_mismatch: "Người nghiệm thu công việc không khớp quản lý hiện hành.", support_identity_mismatch: "Chủ thể hỗ trợ không khớp cặp quản lý–nhân viên."};

function Summary({data}: {data: HandoverSummary}) {
  return <><p className="work-prose"><strong>{data.employee_name}</strong><br />{data.old_manager} → {data.new_manager}</p>
    <dl className="detail-grid">{Object.entries(data.counts).map(([key, count]) => <div key={key}><dt>{counts[key] ?? key}</dt><dd>{count}</dd></div>)}</dl>
    <p className="help-text">Hiệu lực ngay khi HR xác nhận thành công. Giữ nguồn số, tác giả, kết quả đã chốt và nội dung riêng; không đổi hạn, chỉ tiêu hoặc điểm.</p>
    {!!data.cycles.length && <details><summary>Các kỳ đang theo dõi</summary>{data.cycles.map((cycle) => <p key={cycle.id}>{cycle.name} · {cycle.status}</p>)}</details>}
  </>;
}

export function ManagerHandoverReceipt({id}: {id: string}) {
  const query = useQuery({queryKey: ["organization", "handover-receipt", id], queryFn: () => handoverApi.receipt(id)});
  if (query.isPending) return <p role="status">Đang đọc biên nhận bàn giao…</p>;
  if (query.isError) return <p role="alert">{organizationError(query.error)}</p>;
  const row = query.data;
  return <section className="auth-card wide"><h1>Biên nhận bàn giao quản lý</h1><Summary data={row} /><p className="work-prose">Lý do: {row.reason}</p><p>Có hiệu lực: {new Date(row.effective_at).toLocaleString("vi-VN")}</p><p className="help-text">Biên nhận giữ lịch sử bàn giao. Quyền xử lý hồ sơ thuộc quản lý hiện hành.</p></section>;
}

export function ManagerHandoverPanel({employee, canEdit}: {employee: Employee; canEdit: boolean}) {
  const cache = useQueryClient();
  const detail = useContext(DetailContext);
  const [page, setPage] = useState(1), [optionPage, setOptionPage] = useState(1), [search, setSearch] = useState("");
  const [newManager, setNewManager] = useState(""), [reason, setReason] = useState("");
  const [version, setVersion] = useState(employee.updated_at);
  const [result, setResult] = useState<HandoverReceipt | null>(null);
  const request = useRef<{signature: string; id: string} | null>(null);
  const history = useQuery({queryKey: ["organization", "handovers", employee.id, page], queryFn: () => handoverApi.history(employee.id, page)});
  const options = useQuery({queryKey: ["organization", "handover-options", employee.id, optionPage, search], queryFn: () => handoverApi.options(employee.id, optionPage, search), enabled: canEdit});
  const preview = useMutation({mutationFn: (draft: HandoverDraft) => handoverApi.preview(employee.id, draft)});
  const mutation = useMutation({mutationFn: (body: HandoverDraft & {preview_hash: string}) => {
    const signature = JSON.stringify(body);
    if (request.current?.signature !== signature) request.current = {signature, id: crypto.randomUUID()};
    return handoverApi.confirm(employee.id, {...body, client_request_id: request.current.id});
  }, onSuccess: async (row) => {
    setResult(row); setReason(""); setNewManager(""); preview.reset(); request.current = null;
    await Promise.all(["organization", "notifications", "work-management", "progress", "checkins", "feedback", "reviews", "performance", "coaching", "settlements", "dashboard"].map((domain) => cache.invalidateQueries({queryKey: [domain]})));
  }});
  const busy = mutation.isPending || preview.isPending;
  const dirty = reason.trim() !== "" || newManager !== "";
  const stale = employee.updated_at !== version;
  useEffect(() => detail?.registerGuard?.(() => !busy && (!dirty || window.confirm("Bản bàn giao chưa gửi. Đóng và bỏ bản nhập này?"))), [detail, busy, dirty]);
  useEffect(() => {const guard = (event: BeforeUnloadEvent) => {if (dirty || busy) {event.preventDefault(); event.returnValue = "";}}; window.addEventListener("beforeunload", guard); return () => window.removeEventListener("beforeunload", guard);}, [dirty, busy]);
  const reset = () => {preview.reset(); setResult(null);};
  return <section className="auth-card wide manager-handover-panel"><h2>{canEdit ? "Bàn giao quản lý" : "Lịch sử bàn giao quản lý"}</h2>
    {canEdit && <form className="work-form" onSubmit={(event) => {event.preventDefault(); preview.mutate({new_manager_id: newManager, expected_updated_at: version, reason});}}>
      <p>Quản lý hiện tại: <strong>{employee.manager_name ?? "Chưa liên kết"}</strong>. Chỉ đổi người quản lý trực tiếp của nhân viên này.</p>
      <label>Tìm quản lý tiếp nhận<input disabled={busy} value={search} onChange={(event) => {setSearch(event.target.value); setOptionPage(1); setNewManager(""); reset();}} /></label>
      {options.isError && <p role="alert">{organizationError(options.error)}</p>}
      <label>Quản lý mới<select required disabled={busy || options.isFetching} value={newManager} onChange={(event) => {setNewManager(event.target.value); reset();}}><option value="">Chọn quản lý đang hoạt động</option>{options.data?.items.map((option) => <option key={option.id} value={option.id}>{option.display_name} · {option.employee_code}</option>)}</select></label>
      {(options.data?.total ?? 0) > 20 && <Pagination page={optionPage} total={options.data!.total} pending={options.isFetching} onPage={(next) => {setOptionPage(next); setNewManager(""); reset();}} />}
      <label>Lý do bàn giao<textarea required maxLength={6000} disabled={busy} rows={3} value={reason} onChange={(event) => {setReason(event.target.value); reset();}} /></label>
      {stale && <p role="status">Hồ sơ vừa thay đổi. Kiểm tra người quản lý hiện tại rồi <button type="button" onClick={() => {setVersion(employee.updated_at); reset();}}>dùng phiên bản hiện hành</button>.</p>}
      {preview.data ? <div className="confirmation"><Summary data={preview.data} /><p className="work-prose">{reason}</p>{preview.data.blockers.map((blocker, index) => <p role="alert" key={index}>{blockers[blocker.code] ?? "Cần HR đối chiếu trước khi bàn giao."} {blocker.cycle}</p>)}
        <p>Đề nghị KPI/gia hạn đang chờ sẽ dừng do bàn giao, không được tự chấp nhận. Phiếu đã gửi và nội dung riêng giữ nguyên.</p>
        <button type="button" disabled={busy || stale || !!preview.data.blockers.length} onClick={() => mutation.mutate({new_manager_id: newManager, expected_updated_at: version, reason, preview_hash: preview.data!.preview_hash})}>Xác nhận bàn giao ngay</button><button type="button" className="secondary" disabled={busy} onClick={() => preview.reset()}>Chỉnh lại</button>
      </div> : <button disabled={busy || stale || !newManager}>Xem trước bàn giao</button>}
      {preview.isError && <p role="alert">{organizationError(preview.error)}</p>}{mutation.isError && <p role="alert">{organizationError(mutation.error)}</p>}
    </form>}
    {result && <p role="status">Đã bàn giao thành công. <Link href={`/manager-handovers/${result.id}`}>Xem biên nhận</Link></p>}
    {history.isPending && <p role="status">Đang đọc lịch sử…</p>}{history.isError && <p role="alert">{organizationError(history.error)}</p>}
    {history.data?.items.map((row) => <p key={row.id}><Link href={`/manager-handovers/${row.id}`}>{row.old_manager} → {row.new_manager}</Link> · {new Date(row.effective_at).toLocaleString("vi-VN")}</p>)}
    {history.data && history.data.total > 20 && <Pagination page={page} total={history.data.total} pending={history.isFetching} onPage={setPage} />}
  </section>;
}
