"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useAuth } from "../auth/auth-provider";
import { WorkFields } from "../work-management/work-fields";
import { coachingApi, type Detail, type HandoffKind, type Preview, type Turn } from "./api";
import { CoachingError } from "./panel";

export function HandoffForm({thread, turn, dirty}: {thread: Detail; turn: Turn; dirty: (v: boolean) => void}) {
  const {user} = useAuth(), cache = useQueryClient();
  const [kind, setKind] = useState<HandoffKind>("CREATE_WORK"), [page, setPage] = useState(1), [target, setTarget] = useState("");
  const [blocks, setBlocks] = useState<string[]>([]), [note, setNote] = useState(""), [preview, setPreview] = useState<Preview | null>(null);
  const [result, setResult] = useState<Preview | null>(null);
  const [request, setRequest] = useState<{path: string; body: Record<string, unknown>} | null>(null);
  const destinations = useQuery({queryKey: ["coaching", user?.id, user?.role, thread.id, "destinations", kind, page], queryFn: () => coachingApi.destinations(thread.id, kind, page)});
  const mutation = useMutation({mutationFn: (intent: {path: string; body: Record<string, unknown>}) => {
    return coachingApi.write<Preview>(intent.path, intent.body);
  }, onSuccess: async (data) => {
    setRequest(null);
    if (data.result) {setResult(data); dirty(false); await Promise.all(["coaching", "work-management", "checkins", "progress", "notifications"].map((key) => cache.invalidateQueries({queryKey: [key]})));}
    else setPreview(data);
  }});
  const execute = (path: string, body: Record<string, unknown>) => {const intent = {path, body: {...body, client_request_id: crypto.randomUUID()}}; setRequest(intent); mutation.mutate(intent);};
  const locked = mutation.isPending || !!request;
  const options = destinations.data?.items ?? [];
  const chosen = options.find((o) => o.id === target);
  const available = turn.freshness === "CURRENT" && turn.status === "SUCCEEDED";
  const output = turn.output;
  if (!output) return null;
  const choices: [string, string][] = [["answer", output.answer],
    ...output.observations.map((o, i): [string, string] => [`observation:${i}`, o.text]),
    ...output.suggestions.map((s, i): [string, string] => [`suggestion:${i}`, s.text])];
  if (result) return <div role="status" className="confirmation"><p>Đã {result.kind === "CREATE_WORK" ? (result.result?.status === "PROPOSED" ? "tạo đề xuất chờ quản lý duyệt" : "giao công việc") : result.kind === "PREPARE_CHECKIN" ? "lưu chuẩn bị riêng tư cho check-in" : "chia sẻ đoạn đã chọn vào trao đổi công việc"}.</p><p>Hội thoại riêng không được chia sẻ. Bạn có thể về nội dung để tiếp tục quy trình.</p></div>;
  return <section className="work-card coaching-handoff" aria-label="Chuyển lời khuyên thành hành động"><h4>Chọn nội dung và nơi sử dụng</h4><p>Chỉ phần được chọn sẽ chuyển sang quy trình. Hệ thống không tự tạo điểm KPI hoặc xác nhận kết quả.</p>
    <CoachingError error={destinations.error ?? mutation.error} />
    <form className="work-form" onChange={() => {dirty(true); if (!locked) setPreview(null);}} onSubmit={(e) => {
      e.preventDefault(); if (!destinations.data || locked || !available) return;
      const f = new FormData(e.currentTarget), plan = destinations.data.plan;
      const targetVersion = kind === "CREATE_WORK" ? plan.version : kind === "PREPARE_CHECKIN" ? chosen?.preparation_version : chosen?.version;
      if (!targetVersion) return;
      execute(`turns/${turn.id}/handoffs/preview`, {expected_version: thread.version, kind, block_ids: blocks, note,
        target_id: kind === "CREATE_WORK" ? null : target, target_version: targetVersion,
        ...(kind === "CREATE_WORK" ? {work: {expected_version: plan.version, client_request_id: crypto.randomUUID(), title: f.get("title"), acceptance: f.get("acceptance"), source_key: f.get("source"), goal_id: f.get("goal") || null, priority: f.get("priority"), due_at: new Date(String(f.get("due"))).toISOString()}} : {})});
    }}>
      <fieldset disabled={locked || !!preview}><legend>Đoạn lời khuyên muốn dùng · tối đa 4</legend>{choices.map(([id, text]) => <label className="checkbox-label" key={id}><input type="checkbox" checked={blocks.includes(id)} disabled={!blocks.includes(id) && blocks.length >= 4} onChange={(e) => setBlocks((old) => e.target.checked ? [...old, id] : old.filter((b) => b !== id))} />{text}</label>)}</fieldset>
      <fieldset disabled={locked || !!preview}><legend>Nơi sử dụng</legend><label>Hình thức<select value={kind} onChange={(e) => {setKind(e.target.value as HandoffKind); setTarget(""); setPage(1);}}><option value="CREATE_WORK">{user?.role === "MANAGER" ? "Giao công việc" : "Đề xuất công việc"}</option><option value="PREPARE_CHECKIN">Thêm vào chuẩn bị riêng của check-in</option><option value="SHARE_EXCERPT">Chia sẻ đoạn vào trao đổi công việc</option></select></label>
        {kind === "CREATE_WORK" && destinations.data && <WorkFields plan={destinations.data.plan} suggestion={output.suggestions[0]?.text} />}
        {kind !== "CREATE_WORK" && <><label>{kind === "PREPARE_CHECKIN" ? "Buổi check-in cùng kế hoạch" : "Công việc cùng kế hoạch"}<select required value={target} onChange={(e) => setTarget(e.target.value)}><option value="">Chọn nơi nhận</option>{options.map((o) => <option key={o.id} value={o.id} disabled={kind === "PREPARE_CHECKIN" && o.shared}>{o.title}{o.shared ? " · bản chuẩn bị đã chia sẻ" : ""}</option>)}</select></label><div className="row-actions"><button type="button" className="secondary" disabled={page === 1} onClick={() => {setPage(page - 1); setTarget("");}}>Trang trước</button><span>Trang {page}</span><button type="button" className="secondary" disabled={!destinations.data?.has_more} onClick={() => {setPage(page + 1); setTarget("");}}>Trang sau</button></div></>}
        <label>Ý kiến bổ sung của bạn<textarea maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} /></label>
      </fieldset>
      {!preview && <button disabled={locked || !available || !blocks.length || !destinations.data || (kind !== "CREATE_WORK" && !chosen)}>Xem trước nội dung và người nhận</button>}
    </form>
    {preview?.preview && <div className="confirmation"><h5>Nội dung sẽ được lưu</h5><p className="work-prose">{preview.preview.body}</p>
      {preview.preview.work && <p><strong>{String(preview.preview.work.title)}</strong><br />Chuẩn nghiệm thu: {String(preview.preview.work.acceptance)}<br />Hạn: {new Date(String(preview.preview.work.due_at)).toLocaleString("vi-VN")}</p>}
      <p>{kind === "PREPARE_CHECKIN" ? "Chỉ bạn xem được bản chuẩn bị này. Chưa gửi thông báo cho người khác." : `Người nhận: ${user?.role === "MANAGER" ? "nhân viên của kế hoạch" : "quản lý trực tiếp"}. Chỉ nội dung trên được gửi.`}</p>
      <p>{preview.preview.result_status === "PROPOSED" ? "Công việc mới sẽ chờ quản lý duyệt." : kind === "CREATE_WORK" ? "Công việc mới được giao cho nhân viên thực hiện." : "Hội thoại riêng vẫn thuộc riêng bạn."}</p>
      <button type="button" disabled={locked || !available} onClick={() => execute(`handoffs/${preview.id}/confirm`, {content_hash: preview.content_hash})}>Xác nhận lưu nội dung này</button><button type="button" className="secondary" disabled={locked} onClick={() => setPreview(null)}>Chỉnh lại</button>
    </div>}
    {mutation.isError && request && <div className="row-actions"><button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(request!)}>Thử lại cùng yêu cầu</button><button type="button" className="secondary" onClick={() => {setRequest(null); mutation.reset(); setPreview(null); void destinations.refetch();}}>Xem lại · giữ bản nhập</button></div>}
  </section>;
}
