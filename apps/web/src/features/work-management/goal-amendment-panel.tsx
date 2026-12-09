"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Pagination } from "../organization/shared";
import { workApi, type GoalImpact, type Plan } from "./api";
import { WorkError, useWorkCommand, type DraftDirty } from "./workspace";

const time = (value: string) => new Date(value).toLocaleString("vi-VN");
const labels: Record<string, string> = {request: "gửi đề nghị điều chỉnh", accept: "chấp nhận mục tiêu mới", reject: "từ chối điều chỉnh", withdraw: "rút đề nghị"};

export function GoalImpactView({impact}: {impact: GoalImpact}) {
  return <div className="goal-impact"><p className="work-warning">Xem trước theo số đã xác minh hiện tại · áp dụng mục tiêu cho cả kỳ. Đây chưa phải kết quả cuối kỳ.</p>
    <p>{impact.before_kpi_score === null || impact.after_kpi_score === null ? "Chưa đủ dữ liệu: không có điểm KPI tổng để so sánh." : `Điểm KPI dự kiến: ${impact.before_kpi_score} → ${impact.after_kpi_score}`}</p>
    {impact.goals.map((goal) => <article className="work-card" key={goal.goal_id}><h4>{goal.name}</h4>
      <p className="help-text">{goal.direction === "LOWER_IS_BETTER" ? "Chỉ số càng thấp càng tốt" : "Chỉ số càng cao càng tốt"}</p>
      <p>Số đã xác minh: {goal.actual ?? "Chưa có dữ liệu"} {goal.unit} · {goal.source_count} nguồn</p>
      <p>Chỉ tiêu: {goal.before_target} → {goal.after_target} {goal.unit}<br />Trọng số: {goal.before_weight}% → {goal.after_weight}%<br />Đóng góp điểm KPI: {goal.before?.weighted_score ?? "Chưa đủ dữ liệu"} → {goal.after?.weighted_score ?? "Chưa đủ dữ liệu"}</p>
    </article>)}</div>;
}

export function GoalAmendmentPanel({plan, dirty}: {plan: Plan; dirty: DraftDirty}) {
  const [page, setPage] = useState(1);
  const query = useQuery({queryKey: ["work-management", "goal-amendments", plan.id, page], queryFn: () => workApi.goalAmendments(plan.id, page)});
  const [goals, setGoals] = useState(() => plan.goals.map((goal) => ({goal_id: goal.id, target: goal.target, weight: goal.weight})));
  const [versions, setVersions] = useState({expected_version: plan.version, expected_measurement_version: plan.measurement_version ?? 0});
  const [reason, setReason] = useState("");
  const [choice, setChoice] = useState("");
  const [confirmation, setConfirmation] = useState(false);
  const preview = useMutation({mutationFn: (body: Record<string, unknown>) => workApi.write<GoalImpact>(`plans/${plan.id}/goal-amendments/preview`, body)});
  const mutation = useWorkCommand<{version: number; measurement_version: number}>((result) => {setVersions({expected_version: result.version, expected_measurement_version: result.measurement_version}); setReason(""); setConfirmation(false); preview.reset(); dirty(false, "goal-amendment");});
  if (query.isPending) return <p role="status">Đang kiểm tra điều chỉnh mục tiêu…</p>;
  if (query.isError) return <WorkError error={query.error} reload={() => {void query.refetch();}} />;
  const data = query.data;
  if (!data.total && !data.can_propose) return null;
  const pending = data.items.find((row) => row.status === "PENDING");
  const options = data.can_propose ? ["request"] : pending?.actions ?? [];
  const action = options.includes(choice) ? choice : options[0] ?? "";
  const stale = versions.expected_version !== data.version || versions.expected_measurement_version !== data.measurement_version || plan.version !== data.version;
  const busy = mutation.isPending || preview.isPending;
  const clearPreview = () => {preview.reset(); setConfirmation(false); dirty(true, "goal-amendment");};
  const review = () => {
    if (action === "request" || action === "accept") {
      preview.mutate({...versions, ...(action === "request" ? {goals, reason} : {request_id: pending?.id})}, {onSuccess: () => setConfirmation(true)});
    } else setConfirmation(true);
  };
  const send = () => mutation.mutate({path: `plans/${plan.id}/${action === "request" ? "goal-amendments" : "goal-decisions"}`, body: {
    ...versions, reason,
    ...(action === "request" ? {goals} : {request_id: pending?.id, action}),
    ...((action === "request" || action === "accept") ? {preview_hash: preview.data?.preview_hash} : {}),
  }});
  return <details className="work-card goal-amendment-panel" open={!!pending || mutation.isSuccess}>
    <summary>Điều chỉnh mục tiêu KPI{pending ? " · có đề nghị chờ xác nhận" : ""}</summary>
    <p className="help-text">Quản lý đề nghị, nhân viên xác nhận. Trong lúc chờ vẫn dùng mục tiêu hiện hành; số đo và cách đo được giữ nguyên.</p>
    {plan.goal_terms_adjusted && <p className="help-text">Các chỉ tiêu phía trên là mục tiêu hiệu lực đã được hai bên thống nhất điều chỉnh. Bản kế hoạch gốc được giữ trong Lịch sử; các lần điều chỉnh được ghi riêng dưới đây.</p>}
    {data.items.map((row) => <details className="work-card" key={row.id} open={row.status === "PENDING"}>
      <summary>{{PENDING: "Chờ nhân viên xác nhận", ACCEPTED: "Đã áp dụng mục tiêu mới", REJECTED: "Nhân viên đã từ chối", WITHDRAWN: "Quản lý đã rút đề nghị", SUPERSEDED: "Dừng đề nghị do bàn giao quản lý"}[row.status]} · {time(row.created_at)}</summary>
      <p className="work-prose">{row.reason}</p><p className="work-prose">Quản lý đề nghị: {row.requester}<br />Nhân viên nhận: {row.recipient}</p>
      <GoalImpactView impact={row.accepted_impact ?? row.proposed_impact} />
      {row.accepted_impact && <details><summary>Tác động lúc quản lý gửi</summary><GoalImpactView impact={row.proposed_impact} /></details>}
      {row.decision_reason && <p className="work-prose">Quyết định: {row.decision_reason} · {row.resolver} · {row.resolved_at ? time(row.resolved_at) : ""}</p>}
      {row.status === "PENDING" && !data.actionable && <p className="work-warning">Hiện không thể xử lý do trạng thái, thời hạn hoặc quyền thay đổi. Mục tiêu đề nghị chưa có hiệu lực.</p>}
    </details>)}
    {data.total > 20 && <Pagination page={page} total={data.total} pending={query.isFetching} onPage={setPage} />}
    {!!action && <form className="work-form" onSubmit={(event) => {event.preventDefault(); review();}}>
      <label>Thao tác điều chỉnh<select disabled={busy} value={action} onChange={(event) => {setChoice(event.target.value); clearPreview();}}>{options.map((option) => <option key={option} value={option}>{labels[option]}</option>)}</select></label>
      {action === "request" && goals.map((goal, index) => <fieldset key={goal.goal_id} disabled={busy}><legend>{plan.goals.find((row) => row.id === goal.goal_id)?.definition.name}</legend>
        <label>Chỉ tiêu mới<input inputMode="decimal" required value={goal.target} onChange={(event) => {setGoals((rows) => rows.map((row, i) => i === index ? {...row, target: event.target.value} : row)); clearPreview();}} /></label>
        <label>Trọng số mới (%)<input inputMode="decimal" required value={goal.weight} onChange={(event) => {setGoals((rows) => rows.map((row, i) => i === index ? {...row, weight: event.target.value} : row)); clearPreview();}} /></label>
      </fieldset>)}
      <label>Lý do điều chỉnh / quyết định<textarea required maxLength={6000} rows={3} disabled={busy} value={reason} onChange={(event) => {setReason(event.target.value); clearPreview();}} /></label>
      {stale && <p role="status">Kế hoạch hoặc số đo vừa thay đổi. Xem lại dữ liệu rồi <button type="button" onClick={() => {setVersions({expected_version: data.version, expected_measurement_version: data.measurement_version}); preview.reset(); setConfirmation(false);}}>dùng phiên bản hiện hành</button>.</p>}
      {confirmation ? <div className="confirmation">{preview.data && (action === "request" || action === "accept") && <GoalImpactView impact={preview.data} />}
        <p className="work-prose">{reason}</p><p>{action === "accept" ? "Xác nhận sẽ áp dụng mục tiêu mới cho cả kỳ. Toàn bộ nguồn số và lịch sử cũ vẫn được giữ." : action === "request" ? "Gửi để nhân viên xem và quyết định; chưa thay mục tiêu hiệu lực." : "Mục tiêu hiệu lực không thay đổi."}</p>
        <button type="button" disabled={stale || busy} onClick={send}>Xác nhận {labels[action]}</button><button type="button" className="secondary" onClick={() => setConfirmation(false)}>Chỉnh lại</button>
      </div> : <button disabled={stale || busy}>{action === "request" || action === "accept" ? "Xem trước tác động" : "Xem lại quyết định"}</button>}
      {preview.isError && <WorkError error={preview.error} />}{mutation.isError && <WorkError error={mutation.error} />}
    </form>}
    {mutation.isSuccess && <p role="status">Đã lưu quyết định hoặc đề nghị. Kiểm tra trạng thái và mục tiêu hiệu lực phía trên.</p>}
  </details>;
}
