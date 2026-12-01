import type { Plan, Work } from "./api";

/** Shared business fields for normal creation and an explicitly confirmed AI handoff. */
export function WorkFields({plan, initial, suggestion}: {plan: Plan; initial?: Work; suggestion?: string}) {
  const localDue = initial ? new Date(new Date(initial.due_at).getTime() - new Date(initial.due_at).getTimezoneOffset() * 60000).toISOString().slice(0, 16) : "";
  return <>
    <label>Tên công việc<input name="title" required maxLength={200} defaultValue={initial?.title ?? suggestion?.slice(0, 200)} /></label>
    <label>Đầu ra và tiêu chuẩn nghiệm thu<textarea name="acceptance" rows={3} required maxLength={6000} defaultValue={initial?.acceptance} /></label>
    <div className="form-grid"><label>Mã nguồn / hồ sơ duy nhất<input name="source" required maxLength={120} defaultValue={initial?.source_key} placeholder="VD: CSKH-2026-001" /></label><label>Hạn hoàn thành<input name="due" type="datetime-local" required min={`${plan.start_date}T00:00`} max={`${plan.end_date}T23:59`} defaultValue={localDue} /></label></div>
    <div className="form-grid"><label>Mục tiêu<select name="goal" defaultValue={initial?.goal_id ?? ""}><option value="">Việc hỗ trợ · không đo KPI</option>{plan.goals.map((g) => <option key={g.id} value={g.id}>{g.definition.name}</option>)}</select></label><label>Ưu tiên<select name="priority" defaultValue={initial?.priority ?? "NORMAL"}><option value="LOW">Thấp</option><option value="NORMAL">Bình thường</option><option value="HIGH">Cao</option></select></label></div>
  </>;
}
