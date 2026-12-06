"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "../workspace/detail-link";
import { useState } from "react";
import { useAuth } from "../auth/auth-provider";
import { dashboardApi } from "./api";
import { RecentActivities } from "./activities";

function Metric({ label, value, detail }: { label: string; value: string | number; detail?: string }) {
  return <div className="metric"><span>{label}</span><strong>{value}</strong>{detail && <small>{detail}</small>}</div>;
}

function ContinuousSignals({counts, cycle, hr}: {counts: Record<string, number>; cycle: string; hr: boolean}) {
  return <div className="dashboard-task"><div><strong>Việc cần phối hợp tiếp theo</strong><p>Chờ xác minh số liệu: {counts.waiting_measurements ?? 0} · Hỗ trợ đang mở: {counts.open_support_actions ?? 0} · Biên bản chưa đọc: {counts.unreviewed_checkins ?? 0}</p></div><Link href={`/work-management?${hr ? "" : "tab=measurements&"}cycle_id=${cycle}`}>{hr ? "Điều phối tiến trình" : "Mở số liệu & check-in"} →</Link></div>;
}

export function DashboardOverview() {
  const { user } = useAuth();
  const [cycle, setCycle] = useState("");
  const query = useQuery({ queryKey: ["dashboard", user?.id, user?.role, cycle],
    queryFn: () => dashboardApi.get(cycle), enabled: !!user, staleTime: 0 });
  const data = query.data;
  const admin = user?.role === "ADMIN";
  const employee = user?.role === "EMPLOYEE";
  const scopes: Record<string, string> = { HR: "Toàn bộ nhân sự", MANAGER: "Bản thân và nhân viên trực tiếp", EMPLOYEE: "Kết quả của bản thân", ADMIN: "Quản trị tài khoản" };
  return <section className="auth-card dashboard" aria-labelledby="dashboard-title">
    <div className="section-heading"><div><p className="eyebrow">KHÔNG GIAN LÀM VIỆC</p><h1 id="dashboard-title">Tổng quan</h1><p>{scopes[user?.role ?? ""]}</p></div>
      <button type="button" className="secondary" disabled={query.isFetching} onClick={() => { void query.refetch(); }}>{query.isFetching ? "Đang tải…" : "Tải lại"}</button></div>
    {query.isPending && <p role="status">Đang tải tổng quan…</p>}
    {query.isError && <p role="alert">Không tải được tổng quan. Hãy thử tải lại hoặc kiểm tra phiên đăng nhập.</p>}
    {data && !query.isError && <>
      {user?.role === "HR" && !data.continuous && <div className="dashboard-task"><div><strong>Phân công phản hồi</strong><p>Chọn người cần đánh giá, giao phiếu cho nhiều đồng nghiệp hoặc cấp dưới và theo dõi việc gửi.</p></div><Link href="/feedback-administration">Mở phân công phản hồi →</Link></div>}
      <div className="dashboard-task"><div><strong>Phản hồi của tôi</strong><p>{data.pending_feedback} nhiệm vụ còn mở trong các chu kỳ đang hoạt động.</p></div><Link href="/feedback">Mở hộp việc →</Link></div>
      {admin ? <>
        <div className="metric-grid"><Metric label="Tài khoản hoạt động" value={data.active_accounts ?? 0} /><Metric label="Tài khoản đã khóa" value={data.inactive_accounts ?? 0} /></div>
        <h2>Tài khoản theo vai trò</h2><div className="metric-grid">{Object.entries(data.account_roles ?? {}).map(([role, count]) => <Metric key={role} label={role} value={count} />)}</div>
        <div className="row-actions"><Link href="/admin/users">Quản lý tài khoản →</Link><Link href="/settings/scoring">Cấu hình chấm điểm →</Link></div>
      </> : <>
        <div className="dashboard-cycle"><label htmlFor="dashboard-cycle">Chu kỳ đánh giá</label><select id="dashboard-cycle" value={cycle || data.selected_cycle?.id || ""} onChange={(event) => setCycle(event.target.value)} disabled={!data.cycles?.length}>
          {!data.cycles?.length && <option value="">Chưa có chu kỳ trong phạm vi quyền</option>}
          {data.cycles?.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.status === "ACTIVE" ? "Đang hoạt động" : item.status === "CLOSED" ? "Đã đóng" : "Bản nháp"}</option>)}
        </select>{data.cycles_truncated && <small>Hiển thị 100 chu kỳ ưu tiên gần nhất và chu kỳ đang chọn.</small>}</div>

        {data.continuous ? <><h2>Tiến trình kế hoạch & công việc</h2><div className="metric-grid"><Metric label="Kế hoạch đã xác nhận" value={`${data.continuous.acknowledged ?? 0}/${data.continuous.participants ?? 0}`} /><Metric label="Chưa có kế hoạch" value={data.continuous.missing_plans ?? 0} /><Metric label="Công việc cần theo dõi" value={data.continuous.open_work ?? 0} /><Metric label="Bản nộp chờ nghiệm thu" value={data.continuous.submitted ?? 0} /><Metric label="Công việc đang bị vướng" value={data.continuous.blocked ?? 0} /><Metric label="Công việc đã nghiệm thu" value={data.continuous.accepted ?? 0} /></div><ContinuousSignals counts={data.continuous} cycle={data.selected_cycle?.id ?? ""} hr={user?.role === "HR"} /><p className="help-text">Các số này theo dõi công việc, chưa phải điểm hiệu suất. Kết quả cuối kỳ cần dữ liệu đo được xác minh.</p><a className="action-link" href={`/work-management?cycle_id=${data.selected_cycle?.id ?? ""}`}>{user?.role === "HR" ? "Theo dõi thống nhất kế hoạch" : "Mở công việc & mục tiêu"} →</a></> : <>
        <div className="metric-grid dashboard-summary">{user?.role !== "EMPLOYEE" && <Metric label="Nhân viên đang làm việc" value={data.active_employees ?? 0} detail="Trong phạm vi quản lý" />}
          {user?.role !== "EMPLOYEE" && <Metric label="Người tham gia chu kỳ" value={data.participants ?? 0} />}
          <Metric label={employee ? "Trạng thái của tôi" : "Chưa hoàn tất"} value={employee ? data.finalized ? "Đã chốt" : data.stale ? "Cần tính lại" : data.current ? "Đã tính điểm" : "Chưa tính điểm" : data.awaiting_completion ?? 0} detail={employee ? undefined : `${data.finalized ?? 0} người đã chốt kết quả`} />
          <Metric label={employee ? "Điểm của tôi" : "Điểm trung bình hợp lệ"} value={data.average ?? "—"} detail={employee ? undefined : `${data.sample_size ?? 0} kết quả hiện hành / đã chốt`} />
          <Metric label="KPI đã nhập thực tế" value={data.kpi_entry_percent != null ? `${data.kpi_entry_percent}%` : "—"} detail={`${data.kpis_entered ?? 0}/${data.kpis_assigned ?? 0} KPI đã giao; không phải tỷ lệ đạt mục tiêu`} /></div>
        {!data.selected_cycle || !data.participants ? <p className="empty-state">Chưa có người tham gia trong chu kỳ và phạm vi được phép. Bạn vẫn có thể mở hộp việc phản hồi của mình.</p> : <>
          {employee ? <section className="inbox-card"><h2>Đánh giá của tôi</h2><p>Xem KPI, tổng hợp phản hồi và kết quả trong chu kỳ đang chọn.</p><Link className="action-link" href={user?.employee_id ? `/employees/${user.employee_id}/performance?cycle_id=${data.selected_cycle.id}` : `/review-cycles/${data.selected_cycle.id}`}>Xem đánh giá của tôi</Link></section> : <div className="feedback-cards"><section className="inbox-card" aria-labelledby="progress-title"><h2 id="progress-title">Tiến độ đánh giá</h2>
            <dl className="dashboard-list">{[["Chưa tính", data.not_calculated], ["Cần tính lại", data.stale], ["Hiện hành, chưa chốt", data.current], ["Đã chốt", data.finalized]].map(([label, value]) => <div key={String(label)}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
            <p className="help-text">Kết quả cần tính lại không được đưa vào điểm trung bình hoặc phân bố.</p>
            <Link href={`/review-cycles/${data.selected_cycle.id}`}>Mở chu kỳ để tiếp tục công việc →</Link>
          </section><section className="inbox-card" aria-labelledby="bands-title"><h2 id="bands-title">Phân bố điểm hợp lệ</h2>
            <p>{data.sample_size ?? 0} mẫu trong phạm vi được phép.</p>
            {!data.sample_size ? <p>Chưa có điểm hợp lệ để thống kê.</p> : <ul className="dashboard-bars">{Object.entries(data.score_bands ?? {}).map(([band, count]) => <li key={band}><div><span>{band} điểm</span><strong>{count} người</strong></div><progress max={data.sample_size} value={count} aria-label={`${band} điểm: ${count} người`} /></li>)}</ul>}
          </section></div>}
          {!employee && <details className="inbox-card dashboard-departments"><summary>Kết quả theo phòng ban</summary>
            <p className="help-text">{data.selected_cycle.status === "DRAFT" ? "Xem trước theo cơ cấu hiện tại của chu kỳ nháp." : "Phòng ban được ghi nhận lúc kích hoạt chu kỳ; quyền xem theo cơ cấu hiện tại."} Chỉ sử dụng kết quả hợp lệ, hiển thị số mẫu của từng nhóm.</p>
            <div className="table-scroll" tabIndex={0} role="region" aria-label="Kết quả phòng ban, có thể cuộn ngang"><table><thead><tr><th scope="col">Phòng ban</th><th scope="col">Tham gia</th><th scope="col">Số mẫu hợp lệ</th><th scope="col">Điểm trung bình</th></tr></thead><tbody>{data.departments?.map((item) => <tr key={item.id}><th scope="row">{item.name}</th><td>{item.participants}</td><td>{item.sample_size}</td><td>{item.average ?? "—"}</td></tr>)}</tbody></table></div>
            {data.departments_truncated && <p>Hiển thị tối đa 100 nhóm phòng ban.</p>}
          </details>}
        </>}
        </>}
      </>}
      {data.continuous && data.settlement && <section className="auth-card"><h2>Kết quả cuối kỳ đã chốt</h2><div className="metric-grid"><Metric label="Hồ sơ đã chốt" value={data.settlement.finalized} /><Metric label="Có điểm hợp lệ" value={data.settlement.scored} /><Metric label="Không đủ dữ liệu" value={data.settlement.insufficient_data} /><Metric label="Điểm trung bình" value={data.settlement.average ?? "—"} /></div><p>Trung bình chỉ lấy hồ sơ đã chốt có điểm trong phạm vi của bạn, cùng kỳ và chính sách. Hồ sơ thiếu dữ liệu không được tính thành 0.</p><Link href={`/review-cycles/${data.selected_cycle?.id ?? ""}`}>Xem kết quả & giải trình trong kỳ →</Link></section>}
      <RecentActivities items={data.recent_activities ?? []} admin={admin} />
    </>}
  </section>;
}
