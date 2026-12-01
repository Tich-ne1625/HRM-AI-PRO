"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { ApiClientError } from "../../lib/api-client";
import { useAuth } from "../auth/auth-provider";
import { Pagination } from "../organization/shared";
import { coachingApi, type Anchor, type Source, type Thread, type Turn } from "./api";
import { HandoffForm } from "./handoff";

export function CoachingError({error}: {error: Error | string | null}) {
  if (!error) return null;
  const code = typeof error === "string" ? error : error instanceof ApiClientError ? error.code : "network";
  const text: Record<string, string> = {
    ai_not_configured: "Chưa cấu hình Gemini. Bạn vẫn xem được các lượt đã lưu.",
    provider_timeout: "AI phản hồi quá hạn. Câu hỏi vẫn được giữ; bạn có thể thử lại.",
    provider_quota: "Gemini đã hết hạn mức. Thử lại sau khi kiểm tra hạn mức.",
    provider_configuration: "Cấu hình Gemini chưa hợp lệ. Liên hệ người vận hành.",
    provider_model_unavailable: "Model Gemini chưa khả dụng. Kiểm tra cấu hình model.",
    provider_invalid_output: "Câu trả lời AI chưa đúng cấu trúc nên không được sử dụng.",
    provider_blocked: "AI chưa trả lời đầy đủ hoặc phản hồi bị chặn. Bạn có thể điều chỉnh câu hỏi rồi thử lại.",
    coaching_rate_limited: "Vui lòng chờ ít nhất 10 giây; tối đa 5 lượt trong 10 phút.",
    coaching_daily_limit: "Bạn đã dùng hết số lượt cố vấn trong ngày.",
    generation_in_progress: "Đang có lượt AI xử lý. Chờ rồi tải lại trạng thái.",
    generation_expired: "Lượt trước đã quá hạn. Có thể gửi một lượt thử lại mới.",
    stale_version: "Dữ liệu đã thay đổi. Bản nhập được giữ; xem lại rồi xác nhận dùng trạng thái mới.",
    coaching_stale: "Nguồn đã thay đổi. Hãy hỏi lại trước khi chuyển lời khuyên thành công việc.",
    coaching_not_found: "Nội dung không còn thuộc phạm vi của bạn.",
    preparation_already_shared: "Bản chuẩn bị đã chia sẻ. Hãy chỉnh tại Check-in để kiểm soát người nhận.",
    coaching_preview_expired: "Bản xem trước đã hết 5 phút. Xem lại và tạo bản mới.",
    workflow_cutoff: "Đã qua hạn thao tác của kỳ. Liên hệ HR để điều phối.",
    invalid_work_deadline: "Chọn hạn hoàn thành ở tương lai và nằm trong thời gian của kỳ.",
    duplicate_work_source: "Mã hồ sơ này đã được dùng. Kiểm tra việc cũ hoặc chọn mã riêng cho việc mới.",
    invalid_goal: "Mục tiêu phải thuộc đúng phiên bản kế hoạch đang được duyệt.",
    validation_error: "Kiểm tra các trường bắt buộc, độ dài nội dung và thời gian đã nhập.",
    network: "Chưa kết nối được. Bản nhập được giữ; thử lại sẽ dùng cùng mã yêu cầu.",
  };
  return <p role="alert" className="work-error">{text[code] ?? "Chưa thực hiện được. Kiểm tra trạng thái hoặc cấu hình rồi thử lại."}</p>;
}

export function CoachingPanel({anchor, back, dirty}: {anchor: Anchor; back: () => void; dirty: (v: boolean) => void}) {
  const {user} = useAuth(), cache = useQueryClient(), tabsId = useId();
  const identity = [user?.id, user?.role, anchor.kind, anchor.id];
  const [thread, setThread] = useState<string | null>(null), [tab, setTab] = useState(0), [page, setPage] = useState(1), [threadPage, setThreadPage] = useState(1);
  const [question, setQuestion] = useState(""), [selected, setSelected] = useState<Turn | null>(null), [sourceTurn, setSourceTurn] = useState<string | null>(null), [sourcePage, setSourcePage] = useState(1);
  const [handoff, setHandoff] = useState(false), [handoffDirty, setHandoffDirty] = useState(false), [retry, setRetry] = useState<string | null>(null);
  const [pending, setPending] = useState<{path: string; body: Record<string, unknown>} | null>(null);
  const availability = useQuery({queryKey: ["coaching", ...identity, "availability"], queryFn: () => coachingApi.availability(anchor)});
  const threads = useQuery({queryKey: ["coaching", ...identity, "threads", threadPage], queryFn: () => coachingApi.threads(anchor, threadPage)});
  const detail = useQuery({queryKey: ["coaching", ...identity, thread, page], queryFn: () => coachingApi.detail(thread!, page), enabled: !!thread, refetchInterval: (q) => q.state.data?.turns.items.some((t) => t.status === "RUNNING") ? 3000 : false});
  const sources = useQuery({queryKey: ["coaching", ...identity, "sources", sourceTurn, sourcePage], queryFn: () => coachingApi.sources(sourceTurn!, sourcePage), enabled: tab === 1 && !!sourceTurn});
  const selectedDetail = useQuery({queryKey: ["coaching", ...identity, "selected", selected?.id], queryFn: () => coachingApi.sources(selected!.id, 1), enabled: !!selected});
  const [reviewVersion, setReviewVersion] = useState<number | null>(null);
  const dirtyCallback = useRef(dirty);
  useEffect(() => {dirtyCallback.current = dirty;}, [dirty]);
  useEffect(() => {dirtyCallback.current(!!question || !!pending || handoffDirty);}, [question, handoffDirty, pending]);
  const command = useMutation({mutationFn: (intent: {path: string; body: Record<string, unknown>}) => {
    return coachingApi.write<Thread | {turn: Turn; version: number}>(intent.path, intent.body);
  }, onSuccess: async (data) => {
    setPending(null);
    if ("turn" in data) {
      setSelected(data.turn); setReviewVersion(data.version); setSourceTurn(data.turn.id); setSourcePage(1);
      if (data.turn.status === "SUCCEEDED") {setQuestion(""); setRetry(null); dirty(false);} else if (data.turn.status === "FAILED") setRetry(data.turn.id);
    } else {setThread(data.id); setSelected(null); setReviewVersion(data.version); setPage(1);}
    await cache.invalidateQueries({queryKey: ["coaching"]});
  }});
  const execute = (path: string, body: Record<string, unknown>) => {const intent = {path, body: {...body, client_request_id: crypto.randomUUID()}}; setPending(intent); command.mutate(intent);};
  const currentTurn = selectedDetail.data ?? detail.data?.turns.items.find((t) => t.id === selected?.id) ?? selected;
  const changed = reviewVersion !== null && !!detail.data && detail.data.version !== reviewVersion;
  const canWrite = (detail.data?.configured ?? availability.data?.configured) && !command.isPending && !pending;
  const showSources = (id: string) => {setSourceTurn(id); setSourcePage(1); setTab(1);};
  const denied = [availability.error, detail.error, selectedDetail.error, sources.error].some((error) => error instanceof ApiClientError && [401, 403, 404].includes(error.status));
  if (denied) return <section className="coaching-panel"><button type="button" className="secondary" onClick={back}>Về nội dung</button><p role="alert">Nội dung không còn thuộc phạm vi của bạn. Dữ liệu riêng được ẩn.</p></section>;
  return <section className="coaching-panel work-area" aria-label="Cố vấn AI riêng tư">
    <div className="section-heading"><button type="button" className="secondary" onClick={back}>← Về nội dung đang xem</button><span className="work-badge">Riêng tư · {anchor.kind === "CYCLE" ? "Điều phối HR" : user?.role === "MANAGER" ? "Quản lý" : "Nhân viên"}</span></div>
    <div><h3>Cố vấn theo ngữ cảnh</h3><p>{availability.data?.title}</p><p className="help-text">AI hỗ trợ suy nghĩ và chuẩn bị công việc. Lời khuyên không phải điểm đánh giá hay quyết định nhân sự.</p></div>
    <CoachingError error={availability.error ?? threads.error ?? detail.error} />
    {availability.isPending && <p role="status">Đang kiểm tra ngữ cảnh…</p>}
    {availability.data && !availability.data.configured && <p role="status" className="work-warning">Chưa cấu hình Gemini. Lịch sử vẫn xem được; chưa thể gửi câu hỏi mới.</p>}
    <div role="tablist" aria-label="Cố vấn" className="work-tabs" onKeyDown={(e) => {
      const next = e.key === "ArrowRight" ? (tab + 1) % 3 : e.key === "ArrowLeft" ? (tab + 2) % 3 : e.key === "Home" ? 0 : e.key === "End" ? 2 : null;
      if (next !== null) {e.preventDefault(); setTab(next); e.currentTarget.querySelectorAll<HTMLButtonElement>("button")[next]?.focus();}
    }}>{["Trao đổi", "Nguồn", "Lượt trước"].map((name, i) => <button type="button" role="tab" tabIndex={tab === i ? 0 : -1} aria-selected={tab === i} aria-controls={`${tabsId}-panel-${i}`} id={`${tabsId}-tab-${i}`} key={name} onClick={() => setTab(i)}>{name}</button>)}</div>
    <section role="tabpanel" id={`${tabsId}-panel-0`} aria-labelledby={`${tabsId}-tab-0`} hidden={tab !== 0}>
      {!thread && availability.data && <div className="work-empty"><p>Bắt đầu một hội thoại riêng với dữ liệu bạn đang được phép xem. Việc mở hội thoại chưa gọi AI.</p><button disabled={command.isPending || !!pending} onClick={() => execute("threads", {anchor_kind: anchor.kind, anchor_id: anchor.id, expected_version: availability.data!.anchor_version})}>Bắt đầu hội thoại riêng</button></div>}
      {detail.data && <><p className="help-text">Ngữ cảnh có giới hạn nguồn; không suy ra tiến độ tuyến tính theo ngày.</p>
        <form className="work-form" onSubmit={(e) => {e.preventDefault(); if (!canWrite || changed) return; execute(`threads/${thread}/turns`, {question: question.trim(), expected_version: reviewVersion ?? detail.data!.version, ...(retry ? {retry_of: retry} : {})});}}>
          <label>Câu hỏi của bạn<textarea rows={3} required maxLength={4000} value={question} disabled={command.isPending || !!pending} onChange={(e) => {if (!question) setReviewVersion(detail.data!.version); setQuestion(e.target.value); setRetry(null); dirty(true);}} placeholder="Tôi đang vướng ở đâu, cần chuẩn bị gì cho lần rà soát tới?" /></label>
          {changed && <p role="status" className="work-warning">Có cập nhật mới. Bản nhập vẫn được giữ. <button type="button" disabled={!!pending} onClick={() => {setReviewVersion(detail.data!.version); setHandoff(false);}}>Đã xem lại trạng thái mới</button></p>}
          <button disabled={!canWrite || changed || !question.trim()}>{command.isPending ? "AI đang xem xét…" : retry ? "Gửi lượt thử lại mới" : "Gửi câu hỏi"}</button>
        </form>
      </>}
      <CoachingError error={command.error} />{command.isError && pending && <div className="row-actions"><button type="button" disabled={command.isPending} onClick={() => command.mutate(pending!)}>Thử lại cùng yêu cầu</button><button className="secondary" type="button" onClick={() => {setPending(null); command.reset(); void detail.refetch();}}>Bỏ yêu cầu chờ · giữ câu hỏi</button></div>}
      {currentTurn && <Answer turn={currentTurn} sources={() => showSources(currentTurn.id)} />}
      {currentTurn?.status === "SUCCEEDED" && currentTurn.freshness === "CURRENT" && detail.data?.can_handoff && detail.data.facts.cycle_status === "ACTIVE" && <button className="secondary" disabled={command.isPending || selectedDetail.isFetching} onClick={() => setHandoff(true)}>Dùng phần lời khuyên đã chọn…</button>}
      {handoff && currentTurn && detail.data && <HandoffForm key={currentTurn.id} thread={detail.data} turn={currentTurn} dirty={setHandoffDirty} />}
    </section>
    <section role="tabpanel" id={`${tabsId}-panel-1`} aria-labelledby={`${tabsId}-tab-1`} hidden={tab !== 1}>
      <p>Nguồn được giữ tại thời điểm gửi câu hỏi. Nút mở hiện hành có thể hiển thị dữ liệu mới hơn.</p>
      {sources.data && <p><strong>Lượt {sources.data.number} · {sources.data.question}</strong><br /><small>Dữ liệu lúc {new Date(sources.data.as_of).toLocaleString("vi-VN")}</small></p>}
      {!sourceTurn && <p>Chọn “Xem nguồn” ở một câu trả lời.</p>}{sources.isFetching && <p role="status">Đang đối chiếu nguồn…</p>}<CoachingError error={sources.error} />
      {sources.data?.freshness === "RESTRICTED" && <p role="status">Nguồn đã bị thu hồi; nội dung phụ thuộc được ẩn.</p>}
      {sources.data?.sources.items.map((s) => <SourceCard key={s.alias} source={s} />)}
      {sources.data && <Pagination page={sourcePage} total={sources.data.sources.total} pending={sources.isFetching} onPage={setSourcePage} />}
    </section>
    <section role="tabpanel" id={`${tabsId}-panel-2`} aria-labelledby={`${tabsId}-tab-2`} hidden={tab !== 2}>
      <h4>Hội thoại tại ngữ cảnh này</h4>{threads.data?.items.map((t) => <button className="secondary" key={t.id} disabled={!!question || handoffDirty || command.isPending || !!pending} onClick={() => {setThread(t.id); setPage(1); setSelected(null); setSourceTurn(null); setSourcePage(1); setReviewVersion(null); setHandoff(false);}}>Mở hội thoại · {new Date(t.created_at).toLocaleString("vi-VN")}</button>)}
      {threads.data && <Pagination page={threadPage} total={threads.data.total} pending={threads.isFetching} onPage={setThreadPage} />}
      {question && <p>Gửi hoặc xóa câu hỏi đang soạn trước khi chuyển hội thoại.</p>}
      {detail.data?.turns.items.map((t) => <article className="work-card" key={t.id}><h4>Lượt {t.number} · {t.question}</h4><button className="secondary" disabled={handoffDirty} onClick={() => {setSelected(t); setSourceTurn(t.id); setSourcePage(1); setHandoff(false); setTab(0);}}>Xem câu trả lời</button><button className="secondary" onClick={() => showSources(t.id)}>Xem nguồn</button></article>)}
      {detail.data && <Pagination page={page} total={detail.data.turns.total} pending={detail.isFetching} onPage={setPage} />}
    </section>
  </section>;
}

function Answer({turn, sources}: {turn: Turn; sources: () => void}) {
  const output = turn.freshness === "RESTRICTED" ? null : turn.output;
  return <article className="coaching-answer work-card"><h4>Lượt {turn.number} · {turn.question}</h4><small>Dữ liệu lúc {new Date(turn.as_of).toLocaleString("vi-VN")}</small>
    {turn.freshness !== "CURRENT" && <p role="status" className="work-warning">{turn.freshness === "STALE" ? "Dữ liệu đã thay đổi. Đây là lời khuyên theo nguồn cũ; hỏi lại trước khi thực hiện." : "Quyền đối với nguồn đã thay đổi. Câu trả lời được ẩn."}</p>}
    {turn.status === "RUNNING" && <p role="status">Đang xử lý câu hỏi…</p>}<CoachingError error={turn.error_code} />
    {output && <><p className="work-prose">{output.answer}</p>{output.observations.length > 0 && <><h5>Điều quan sát được</h5>{output.observations.map((o, i) => <p key={i}>{o.text} <button type="button" className="secondary" onClick={sources}>{o.source_ids.join(", ")}</button></p>)}</>}
      {[{title: "Giả thuyết cần kiểm tra", items: output.hypotheses}, {title: "Câu hỏi cần làm rõ", items: output.clarifying_questions}, {title: "Gợi ý tiếp theo", items: output.suggestions.map((s) => s.text)}, {title: "Giới hạn", items: output.limitations}].filter((g) => g.items.length).map((g) => <div key={g.title}><h5>{g.title}</h5><ul>{g.items.map((text, i) => <li key={i}>{text}</li>)}</ul></div>)}
      <button type="button" className="secondary" onClick={sources}>Xem nguồn của lượt này</button></>}
    {turn.omitted > 0 && <p className="help-text">Một số nguồn không được đưa vào vì giới hạn ngữ cảnh.</p>}
  </article>;
}

const names: Record<string, string> = {plan: "Kế hoạch", goal: "Mục tiêu KPI", work: "Công việc", checkin: "Check-in", preparation: "Chuẩn bị đã chia sẻ", publication: "Biên bản công bố", ledger: "Trạng thái nguồn đo", measurement: "Số đo", support: "Việc hỗ trợ", work_event: "Trao đổi công việc", submission: "Bằng chứng", coordination: "Điều phối tổng hợp"};
const fields: Record<string, string> = {baseline: "Ban đầu", direction: "Chiều mục tiêu", source_rule: "Quy tắc nguồn", numerator_rule: "Quy tắc tử số", denominator_rule: "Quy tắc mẫu số", milestones: "Các mốc", weight: "Trọng số mốc", name: "Tên", objective: "Mục tiêu", status: "Trạng thái", title: "Công việc", acceptance: "Tiêu chuẩn nghiệm thu", actual: "Kết quả đã xác minh", target: "Chỉ tiêu", unit: "Đơn vị", method: "Cách tổng hợp", data_status: "Tình trạng dữ liệu", source_count: "Số nguồn", blocked: "Đang vướng", blocker: "Vướng mắc", due_at: "Hạn", body: "Nội dung", evidence: "Bằng chứng", scheduled_at: "Lịch hẹn", publication: "Bản công bố", acknowledged: "Đã xác nhận", value: "Giá trị", numerator: "Tử số", denominator: "Mẫu số", suspended: "Tạm ngừng tính", counts: "Số lượng theo trạng thái", work: "Công việc", measurements: "Số đo", checkins: "Check-in", support: "Hỗ trợ", plans: "Kế hoạch", overdue_checkins: "Check-in quá hạn", overdue_work: "Việc quá hạn", overdue_support: "Hỗ trợ quá hạn", shared_preparations: "Chuẩn bị được công bố"};
const values: Record<string, string> = {HIGHER_IS_BETTER: "Cao hơn là tốt hơn", LOWER_IS_BETTER: "Thấp hơn là tốt hơn", NO_DATA: "Chưa có số đã xác minh", RULE_INCOMPATIBLE: "Cần kiểm tra cách đo", AVAILABLE: "Có dữ liệu xác minh", SUM: "Cộng các phần phát sinh", LAST: "Lấy số chốt gần nhất", RATIO: "Tỷ lệ từ tổng tử / tổng mẫu", MILESTONE: "Mốc hoàn thành", DRAFT: "Đang soạn", SUBMITTED: "Đã nộp · chờ kiểm tra", VERIFIED: "Đã xác minh", REJECTED: "Không chấp nhận", RETURNED: "Cần bổ sung", APPROVED: "Đã duyệt", PROPOSED: "Đề xuất chờ duyệt", TODO: "Chưa bắt đầu", IN_PROGRESS: "Đang thực hiện", CHANGES_REQUESTED: "Cần bổ sung", ACCEPTED: "Đã nghiệm thu", CANCELLED: "Đã hủy", SCHEDULED: "Đã lên lịch", OPEN: "Đang trao đổi", PUBLISHED: "Đã công bố", DONE: "Đã hoàn thành", VALUE: "Giá trị khai báo", VOID: "Rút nguồn", created: "Tạo việc", comment: "Trao đổi"};
function display(value: unknown): string {
  if (value === null) return "Chưa có dữ liệu";
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (Array.isArray(value)) return value.map(display).join(" · ");
  if (typeof value === "object") return Object.entries(value as Record<string, unknown>).map(([k, v]) => `${fields[k] ?? values[k] ?? k}: ${display(v)}`).join(" · ");
  return values[String(value)] ?? String(value);
}
function SourceCard({source}: {source: Source}) {
  return <article className="work-card"><h4>{source.alias} · {names[source.kind] ?? "Nguồn tham chiếu"}</h4><small>Phiên bản đã dùng: {source.version.length > 16 ? "Dấu vết được lưu" : source.version}</small><dl>{Object.entries(source.data).filter(([k, v]) => !["provenance_hash", "version", "effective_number"].includes(k) && v !== "" && !(Array.isArray(v) && v.length === 0)).map(([k, v]) => <div key={k}><dt>{fields[k] ?? k}</dt><dd className="work-prose">{display(v)}</dd></div>)}</dl>{source.href?.startsWith("/") && !source.href.startsWith("//") && <a href={source.href} target="_blank" rel="noopener noreferrer">Mở dữ liệu hiện hành ở tab mới</a>}</article>;
}
