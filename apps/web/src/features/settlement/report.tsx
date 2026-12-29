"use client";

import { useContext, useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "../workspace/detail-link";
import { useAuth } from "../auth/auth-provider";
import { demoApi } from "../demo/api";
import { Pagination } from "../organization/shared";
import { ApiClientError } from "../../lib/api-client";
import { useWorkCommand, WorkError } from "../work-management/workspace";
import { settlementApi, type Evidence, type Settlement, type Score, type Source } from "./api";
import { progressApi } from "../progress/api";
import { DetailContext } from "../workspace/detail-context";

const states: Record<string, string> = {PREPARING: "Đang đối soát", PUBLISHED: "Đã công bố · chờ phản hồi", STALE: "Căn cứ đã thay đổi · cần công bố lại", FINALIZED: "HR đã chốt"};
const issueLabels: Record<string, string> = {measurement_missing: "KPI chưa có đủ số đo xác minh", source_needs_disposition: "Quản lý cần quyết định đối soát nguồn chờ hoặc đang treo", reconciliation_open: "Cửa sổ đối soát chưa đóng", feedback_incomplete: "Chưa đủ tự đánh giá, phản hồi quản lý hoặc phiếu bắt buộc", scoring_incompatible: "Cách đo hoặc chính sách chưa tương thích", plan_not_acknowledged: "Kế hoạch chưa được thống nhất đúng phiên bản", feedback_inconsistent: "Dữ liệu phản hồi cần được kiểm tra"};
const errorLabels: Record<string, string> = {settlement_not_due: "Chỉ công bố sau hạn xác minh ghi bên trên.", review_stale: "Căn cứ vừa thay đổi. Tải lại, xem trước rồi xác nhận lại.", settlement_not_ready: "Còn câu hỏi hoặc bước đối soát cần xử lý.", settlement_response_open: "Chưa hết thời gian để nhân viên phản hồi.", settlement_outcome_invalid: "Loại kết quả phải phù hợp với dữ liệu hiện có.", settlement_case_deadline: "Hai hạn đối soát phải ở tương lai và theo đúng thứ tự.", settlement_case_source: "Chỉ chọn nguồn đã nộp trước hạn nhập của kỳ.", settlement_case_state: "Phiếu đã chuyển bước hoặc hết thời gian phê duyệt.", settlement_disposition_exists: "Nguồn này đã có quyết định đối soát.", settlement_plan_required: "Cần thống nhất kế hoạch trước khi lập kết quả cuối kỳ.", workflow_cutoff: "Đã qua hạn thao tác này.", request_id_conflict: "Lệnh này đã được ghi nhận với nội dung khác; hãy tải lại."};
const time = (value: string | null, zone?: string) => value ? new Date(value).toLocaleString("vi-VN", {timeZone: zone}) : "—";

function CommandError({error}: {error: Error | null}) {
  return error instanceof ApiClientError && errorLabels[error.code] ? <p role="alert">{errorLabels[error.code]}</p> : <WorkError error={error} />;
}

function Scores({result}: {result: Score | null}) {
  return result ? <dl className="metric-grid"><div><dt>Điểm KPI</dt><dd>{result.kpi_score}</dd></div><div><dt>Phản hồi 360</dt><dd>{result.feedback_score}</dd></div><div><dt>Điểm tổng</dt><dd>{result.final_score}</dd></div></dl> : <p className="state-notice">Không đủ dữ liệu · chưa có điểm tổng. Đây không phải điểm 0 hoặc kết luận không đạt.</p>;
}

function SourceDetail({source}: {source: Source}) {
  const [open, setOpen] = useState(false);
  const {user} = useAuth();
  const query = useQuery({queryKey: ["progress", "settlement-source", user?.id, user?.role, source.measurement_id, source.number], queryFn: () => progressApi.measurement(source.measurement_id, 1, source.number), enabled: open && user?.role !== "HR" && user?.role !== "ADMIN"});
  const selected = query.data?.selected_revision;
  return <details onToggle={e => setOpen(e.currentTarget.open)}><summary>{source.source_key} · bản {source.number} · {time(source.occurred_at)}</summary>
    <p>{source.payload.value != null ? `Giá trị: ${source.payload.value}` : source.payload.numerator != null ? `Tử / mẫu: ${source.payload.numerator} / ${source.payload.denominator}` : `Mốc ${Number(source.milestone) + 1}`}</p>
    {query.isPending && <p role="status">Đang kiểm tra quyền đọc bằng chứng…</p>}{query.isError && <CommandError error={query.error} />}
    {!query.isError && selected && <><p className="plain-text">{selected.payload.body}</p>{selected.payload.url && <a href={String(selected.payload.url)} target="_blank" rel="noopener noreferrer">Mở tài liệu bằng chứng</a>}<p>Bản số đo được ghim trong kết quả; số hiện hành có thể đã thay đổi.</p></>}
  </details>;
}

function Sources({evidence, result}: {evidence: Evidence; result?: Score | null}) {
  return <><p>Điểm được tính từ nguồn đã xác minh theo chính sách đóng băng: KPI {evidence.policy?.kpi_weight}%, phản hồi {evidence.policy?.feedback_weight}%; trần KPI {evidence.policy?.kpi_cap ?? "không giới hạn"}. Số hiển thị được làm tròn; công thức dùng số chính xác.</p>
    {evidence.issues.length > 0 && <ul>{evidence.issues.map((i, n) => <li key={n}>{issueLabels[i.code] ?? "Dữ liệu cần kiểm tra"}{i.blocking ? " · cần xử lý trước công bố" : " · chưa đủ căn cứ để có điểm"}</li>)}</ul>}
    {evidence.progress?.goals.map(g => <details key={g.goal_id} className="auth-card"><summary><strong>{g.name}</strong> · {g.actual ?? "Thiếu số"}/{g.target} {g.unit} · {g.weight}%</summary><p>{({SUM: "Cộng phát sinh", LAST: "Số đo mới nhất", RATIO: "Tỷ lệ tử / mẫu", MILESTONE: "Mốc nghiệm thu"} as Record<string, string>)[g.method]} · {g.direction === "LOWER_IS_BETTER" ? "Thấp hơn tốt hơn" : "Cao hơn tốt hơn"} · {g.sources.length} nguồn xác minh</p>
      <p>Điểm quy đổi: {result?.items?.find(i => i.goal_id === g.goal_id)?.normalized_score ?? "—"}; đóng góp vào KPI: {result?.items?.find(i => i.goal_id === g.goal_id)?.weighted_score ?? "—"}.</p><ul>{g.sources.map(s => <li key={s.revision_id}><SourceDetail source={s} /></li>)}</ul>{!g.sources.length && <p>Chưa có nguồn hiệu lực cho KPI này.</p>}</details>)}
    {!!evidence.excluded_sources?.length && <details><summary>Nguồn không được tính trong gói này ({evidence.excluded_sources.length})</summary><ul>{evidence.excluded_sources.map(source => <li key={source.revision_id}><strong>{source.source_key}</strong> · {source.suspended ? "Nguồn công việc đang treo" : source.retired ? "Đã rút khỏi số liệu" : "Bản khai chưa được chấp nhận"}<p className="plain-text">{source.disposition ?? "Không cộng bản này; bản xác minh trước chỉ được dùng nếu vẫn còn hiệu lực."}</p></li>)}</ul></details>}
    <p>{evidence.open_optional_count ?? 0} phiếu phản hồi không bắt buộc chưa gửi; chưa được đưa vào điểm.</p>
    {(evidence.outstanding?.length ?? 0) > 0 && <details><summary>Việc còn mở tại lần công bố ({evidence.outstanding!.length})</summary><p>Cần ghi hướng xử lý trong nhận xét; hệ thống không tự đánh dấu hoàn thành hoặc tạo việc kỳ sau.</p><ul>{evidence.outstanding!.map(item => <li key={`${item.kind}:${item.id}`}>{item.title} · {item.owner === "EMPLOYEE" ? "Nhân viên" : "Quản lý / người hỗ trợ"} · hạn {time(item.due_at)}</li>)}</ul></details>}
    {!evidence.progress && <p>HR xem kết quả và tình trạng quy trình. Quản lý chịu trách nhiệm xác minh nguồn định lượng.</p>}
  </>;
}

export function SettlementReport({employeeId, cycleId}: {employeeId: string; cycleId: string}) {
  const {user} = useAuth();
  const [page, setPage] = useState(1);
  const query = useQuery({queryKey: ["settlements", user?.id, user?.role, employeeId, cycleId, page], queryFn: () => settlementApi.employee(employeeId, cycleId, page), enabled: !!user && user.role !== "ADMIN"});
  if (!user || user.role === "ADMIN") return <p role="alert">Bạn không có quyền xem hồ sơ này.</p>;
  if (query.isPending) return <p role="status">Đang đối soát căn cứ cuối kỳ…</p>;
  if (query.isError) return <CommandError error={query.error} />;
  return <SettlementContent key={`${user.id}:${user.role}:${employeeId}:${cycleId}`} row={query.data} page={page} setPage={setPage} reload={() => {void query.refetch();}} />;
}

function SettlementContent({row, page, setPage, reload}: {row: Settlement; page: number; setPage: (p: number) => void; reload: () => void}) {
  const {user} = useAuth();
  const [tab, setTab] = useState("Kết quả");
  const demoStatus = useQuery({queryKey: ["demo", "status"], queryFn: demoApi.status, staleTime: 30_000, retry: false});
  const advanceDemo = useMutation({
    mutationFn: (stage: "VERIFICATION_DUE" | "RESPONSE_DUE") => demoApi.advanceCycle(row.cycle_id, stage),
    onSuccess: () => reload(),
  });
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const body = drafts[tab] ?? "";
  const setBody = (value: string) => setDrafts(old => ({...old, [tab]: value}));
  const [confirm, setConfirm] = useState<"publish" | "finalize" | null>(null);
  const [optionalAck, setOptionalAck] = useState(false);
  const [confirmationKey, setConfirmationKey] = useState("");
  const currentKey = `${row.version}:${row.preview?.hash ?? row.publication?.content_hash}:${body}:${optionalAck}`;
  const confirmationCurrent = confirm !== null && confirmationKey === currentKey;
  const beginConfirmation = (mode: "publish" | "finalize") => {setConfirm(mode); setConfirmationKey(currentKey);};
  const [selected, setSelected] = useState<string[]>([]);
  const [inputDue, setInputDue] = useState(""), [verifyDue, setVerifyDue] = useState("");
  const mutation = useWorkCommand(() => {setBody(""); setConfirm(null); setSelected([]); reload();});
  const detail = useContext(DetailContext);
  useEffect(() => detail?.registerGuard?.(() => !mutation.isPending && (!Object.values(drafts).some(v => v.trim()) || window.confirm("Bản nhập chưa gửi. Đóng và bỏ bản nhập này?"))), [detail, drafts, mutation.isPending]);
  useEffect(() => {
    if (!Object.values(drafts).some(v => v.trim())) return;
    const guard = (event: BeforeUnloadEvent) => {event.preventDefault();};
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [drafts]);
  const pub = row.publication;
  const evidence = pub?.evidence ?? row.preview?.evidence;
  const roleActions = user?.role === "HR" ? ["finalize", "case_decision"] : user?.role === "MANAGER" ? ["publish", "request_case", "dispose", "reply", "acknowledge", "question", "dissent"] : user?.role === "EMPLOYEE" ? ["acknowledge", "question", "dissent"] : [];
  const can = (action: string) => roleActions.includes(action) && row.actions.includes(action);
  const send = (action: string, extra: Record<string, unknown> = {}) => mutation.mutate({path: `/api/v1/settlements/participants/${row.participant_id}/${action}`, body: {expected_version: row.version, body: body.trim() || "Đã đọc kết quả được công bố", ...extra}});
  const optionalCount = pub?.evidence.open_optional_count ?? 0;
  const unanswered = row.discussions.filter(d => ["QUESTION", "DISSENT"].includes(d.kind) && !d.answered);
  const next = row.status === "FINALIZED" ? "Hồ sơ đã khóa; chỉ đọc" : row.pending_questions ? "Quản lý cần trả lời giải trình" : row.status === "STALE" ? "Quản lý cần đối soát và công bố lại" : pub ? "Nhân viên xem và phản hồi; HR chốt sau hạn" : "Quản lý đối soát nguồn và công bố sau hạn xác minh";
  return <section className="auth-card wide settlement-report"><p className="eyebrow">KẾT QUẢ CUỐI KỲ · CONTINUOUS</p><h1>{row.display_name}</h1><p>{row.cycle_name} · <strong>{states[row.status] ?? row.status}</strong></p><p role="status">{next}</p>
    <p>Hạn xác minh: {time(row.schedule.verification_due_at, row.schedule.timezone)}. {row.response_due_at && <>Hạn phản hồi hiệu lực: <strong>{time(row.response_due_at, row.schedule.timezone)}</strong>.</>} Múi giờ: {row.schedule.timezone}.</p>
    <div className="row-actions">
      <button type="button" className="secondary" disabled={mutation.isPending} onClick={reload}>Kiểm tra trạng thái mới</button>
      {demoStatus.data?.demo_mode && row.cycle_status === "ACTIVE" && row.status !== "FINALIZED" && (user?.role === "MANAGER" || user?.role === "HR") && (
        <>
          {user.role === "MANAGER" && !row.can_publish && (
            <button type="button" className="secondary" disabled={advanceDemo.isPending} onClick={() => advanceDemo.mutate("VERIFICATION_DUE")}>
              {advanceDemo.isPending ? "Đang mở…" : "Demo: Mở khóa công bố ngay"}
            </button>
          )}
          {user.role === "HR" && row.publication && (
            <button type="button" className="secondary" disabled={advanceDemo.isPending} onClick={() => advanceDemo.mutate("RESPONSE_DUE")}>
              {advanceDemo.isPending ? "Đang mở…" : "Demo: Qua hạn 72h để chốt ngay"}
            </button>
          )}
        </>
      )}
    </div>
    <nav className="context-tabs" aria-label="Hồ sơ kết quả cuối kỳ">{["Kết quả", "Căn cứ", "Giải trình & lịch sử"].map(t => <button className="secondary" key={t} aria-current={tab === t ? "page" : undefined} disabled={mutation.isPending} onClick={() => setTab(t)}>{t}</button>)}</nav>
    {tab === "Kết quả" && <><h2>{pub ? `Bản công bố ${pub.number}` : "Xem trước · chưa công bố"}</h2><Scores result={pub?.result ?? (!pub ? row.preview?.result ?? null : null)} />{pub && <p className="plain-text">{pub.body}</p>}{!pub && <p>Chỉ quản lý công bố nhận xét và căn cứ. HR chưa có hồ sơ để chốt.</p>}
      {can("acknowledge") && <button disabled={mutation.isPending} onClick={() => send("discuss", {publication_id: pub!.id, kind: "ACKNOWLEDGE"})}>Đã đọc kết quả</button>}<p>Đã đọc không có nghĩa là đồng ý với đánh giá.</p>
      {can("publish") && !row.can_publish && <p className="state-notice">Chờ hết hạn xác minh và xử lý các cảnh báo trong tab Căn cứ trước khi công bố.</p>}
      {(can("publish") || can("finalize")) && <><label htmlFor="settlement-reason">{can("publish") ? "Nhận xét chuyên môn và giải thích kết quả" : "Ghi nhận kiểm tra quy trình và ý kiến còn khác"}</label><textarea id="settlement-reason" maxLength={6000} value={body} onChange={e => {setBody(e.target.value); setConfirm(null);}} />
        {can("publish") && <><p>{row.preview?.result ? "Đề nghị có điểm từ số liệu xác minh." : "Đề nghị không đủ dữ liệu, không có điểm tổng."} Công bố sẽ thông báo cho người liên quan và dành ít nhất 72 giờ phản hồi.</p><button disabled={!row.can_publish || !body.trim() || mutation.isPending} onClick={() => beginConfirmation("publish")}>Xem trước công bố</button></>}
        {can("finalize") && optionalCount > 0 && <label className="checkbox-label"><input type="checkbox" checked={optionalAck} onChange={e => setOptionalAck(e.target.checked)} />Đã kiểm tra {optionalCount} phiếu không bắt buộc chưa gửi; chúng không được tính vào kết quả.</label>}
        {can("finalize") && <button disabled={!body.trim() || mutation.isPending || (!!pub?.evidence.open_optional_count && !optionalAck)} onClick={() => beginConfirmation("finalize")}>Kiểm tra để chốt hồ sơ</button>}
        {confirmationCurrent && <div className="confirmation" role="group" aria-label="Xác nhận kết quả cuối kỳ"><p className="plain-text">{body}</p>{confirm === "publish" && <Scores result={row.preview?.result ?? null} />}<p>{confirm === "finalize" ? "Chốt đúng bản công bố này và khóa các thao tác thay đổi dữ liệu." : "Công bố gói căn cứ hiện tại; bản cũ vẫn giữ trong lịch sử."}</p><button disabled={mutation.isPending} onClick={() => confirm === "publish" ? send("publish", {expected_hash: row.preview!.hash, outcome: row.preview!.result ? "SCORED" : "INSUFFICIENT_DATA"}) : send("finalize", {publication_id: pub!.id, expected_hash: pub!.content_hash, acknowledge_open_optional_count: pub!.evidence.open_optional_count ?? 0})}>Xác nhận {confirm === "publish" ? "công bố" : "chốt"}</button><button className="secondary" disabled={mutation.isPending} onClick={() => setConfirm(null)}>Hủy</button></div>}
      </>}
    </>}
    {tab === "Căn cứ" && <>{evidence && <Sources evidence={evidence} result={pub ? pub.result : row.preview?.result} />}{row.status === "STALE" && row.preview && <details><summary>Căn cứ hiện hành khác bản công bố</summary><Sources evidence={row.preview.evidence} result={row.preview.result} /></details>}
      {(can("dispose") || can("request_case") || can("case_decision")) && <label htmlFor="settlement-source-reason">Nội dung quyết định hoặc đề nghị đối soát<textarea id="settlement-source-reason" maxLength={6000} value={body} onChange={e => setBody(e.target.value)} /></label>}
      {can("dispose") && (row.preview?.evidence.excluded_sources ?? []).filter(s => !s.disposition && (s.suspended || ["DRAFT", "SUBMITTED", "RETURNED"].includes(s.status))).map(s => <div className="auth-card" key={s.revision_id}><p>Nguồn {s.source_key} · {s.status}{s.suspended ? " · đang treo" : ""}. Số chưa được chấp nhận không được tự cộng vào kết quả.</p><label><input type="checkbox" checked={selected.includes(s.measurement_id)} onChange={e => setSelected(old => e.target.checked ? [...old, s.measurement_id] : old.filter(id => id !== s.measurement_id))} />Chọn nguồn để đề nghị đối soát</label><button className="secondary" disabled={!body.trim() || mutation.isPending} onClick={() => send("dispositions", {measurement_id: s.measurement_id, revision_id: s.revision_id})}>Ghi quyết định đối soát</button></div>)}
      {can("request_case") && <details><summary>Đề nghị cửa sổ sửa số sau hạn</summary><p>Chỉ áp dụng nguồn đã nộp trước cutoff. HR cho phép thời gian; nhân viên bổ sung và quản lý xác minh.</p>
        {(row.preview?.evidence.progress?.goals ?? []).flatMap(g => g.sources).map(s => <label className="checkbox-label" key={s.measurement_id}><input type="checkbox" checked={selected.includes(s.measurement_id)} onChange={e => setSelected(old => e.target.checked ? [...old, s.measurement_id] : old.filter(id => id !== s.measurement_id))} />{s.source_key}</label>)}
        <label>Hạn nhân viên nộp bổ sung<input type="datetime-local" value={inputDue} onChange={e => setInputDue(e.target.value)} /></label><label>Hạn quản lý xác minh<input type="datetime-local" value={verifyDue} onChange={e => setVerifyDue(e.target.value)} /></label><p>Hai ô thời gian dùng múi giờ trình duyệt; hạn được hiển thị lại theo múi giờ kỳ sau khi gửi.</p><button disabled={!selected.length || !body.trim() || !inputDue || !verifyDue || mutation.isPending} onClick={() => send("cases", {measurement_ids: [...new Set(selected)], input_due_at: new Date(inputDue).toISOString(), verification_due_at: new Date(verifyDue).toISOString()})}>Gửi HR duyệt cửa sổ</button></details>}
      {row.cases.map(c => <section className="auth-card" key={c.id}><h3>Phiếu đối soát · {({REQUESTED: "Chờ HR duyệt", APPROVED: "Được mở", REJECTED: "Không được mở", CLOSED: "Đã đóng"} as Record<string, string>)[c.status]}</h3><p className="plain-text">{c.reason}</p><p>Nộp đến {time(c.input_due_at, row.schedule.timezone)} · xác minh đến {time(c.verification_due_at, row.schedule.timezone)}</p>{can("case_decision") && ["REQUESTED", "APPROVED"].includes(c.status) && <>{(c.status === "REQUESTED" ? ["approve", "reject"] : ["close"]).map(action => <button className="secondary" key={action} disabled={!body.trim() || mutation.isPending} onClick={() => send(`cases/${c.id}`, {expected_case_version: c.version, action})}>{({approve: "Cho phép cửa sổ", reject: "Từ chối cửa sổ", close: "Đóng cửa sổ"} as Record<string, string>)[action]}</button>)}</>}</section>)}
      <Link href={`/work-management?cycle_id=${row.cycle_id}`}>Xem công việc và sổ đo trong phạm vi</Link>
    </>}
    {tab === "Giải trình & lịch sử" && <><p>{row.pending_questions} câu hỏi/ý kiến chưa được trả lời. Nội dung tại đây được chia sẻ với nhân viên, quản lý và HR.</p>
      {(can("question") || can("reply")) && <label>Nội dung giải trình hoặc phản hồi<textarea maxLength={6000} value={body} onChange={e => setBody(e.target.value)} /></label>}
      {can("question") && <><button disabled={!body.trim() || mutation.isPending} onClick={() => send("discuss", {publication_id: pub!.id, kind: "QUESTION"})}>Yêu cầu làm rõ</button><button className="secondary" disabled={!body.trim() || mutation.isPending} onClick={() => send("discuss", {publication_id: pub!.id, kind: "DISSENT"})}>Ghi ý kiến khác</button></>}
      {row.discussions.map(d => <article key={d.id} className="auth-card"><strong>{({QUESTION: "Yêu cầu làm rõ", DISSENT: "Ý kiến khác", REPLY: "Quản lý trả lời", ACKNOWLEDGE: "Đã đọc", FINALIZE: "HR chốt"} as Record<string, string>)[d.kind]}</strong><p className="plain-text">{d.body}</p><small>{time(d.created_at, row.schedule.timezone)}</small>{can("reply") && unanswered.some(q => q.id === d.id) && <button className="secondary" disabled={!body.trim() || mutation.isPending} onClick={() => send("discuss", {publication_id: d.publication_id, kind: "REPLY", reply_to_id: d.id})}>Gửi trả lời cho ý kiến này</button>}</article>)}
      <Pagination page={page} total={Math.max(row.discussion_count, row.history_total, row.case_event_count)} pending={mutation.isPending} onPage={setPage} />
      {row.has_dissent && <p className="state-notice">Có ý kiến khác được ghi nhận; trả lời không đồng nghĩa nhân viên đồng ý.</p>}
      {row.case_events.map(event => <article className="auth-card" key={event.id}><strong>Đối soát · {({case_requested: "Quản lý đề nghị", case_approve: "HR cho phép", case_reject: "HR từ chối", case_close: "HR đóng cửa sổ"} as Record<string, string>)[event.kind]}</strong><p className="plain-text">{event.body}</p><small>{time(event.created_at, row.schedule.timezone)}</small></article>)}
      <details><summary>Lịch sử công bố</summary>{row.history.map(h => <article className="auth-card" key={h.id}><h3>Bản {h.number} · {time(h.created_at)}</h3><p className="plain-text">{h.body}</p><Scores result={h.result} /></article>)}</details>
    </>}
    {mutation.isError && <CommandError error={mutation.error} />}
  </section>;
}
