"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../../lib/api-client";
import { useAuth } from "../auth/auth-provider";
import { Pagination } from "../organization/shared";
import { WorkError } from "../work-management/workspace";
import Link from "../workspace/detail-link";

type Queue = {total: number; items: {participant_id: string; employee_id: string; employee_code: string; display_name: string; department_name: string; manager_name: string; status: string; response_due_at: string | null; has_plan: boolean; can_assign_feedback: boolean}[]};
const stages: Record<string, string> = {PREPARING: "Quản lý đối soát / chuẩn bị", PUBLISHED: "Đã công bố · xem hạn phản hồi", STALE: "Quản lý cần công bố lại", FINALIZED: "Đã chốt hồ sơ"};

export function SettlementQueue({id}: {id: string}) {
  const {user} = useAuth();
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState({q: "", department: "", manager: "", state: ""});
  const params = new URLSearchParams({page: String(page), ...Object.fromEntries(Object.entries(filters).filter(([,value]) => value))});
  const query = useQuery({queryKey: ["settlements", "queue", user?.id, user?.role, id, page, filters], queryFn: () => apiFetch<Queue>(`/api/v1/settlements/cycles/${id}/queue?${params}`), enabled: user?.role === "HR"});
  if (user?.role !== "HR") return null;
  return <section className="auth-card wide"><h2>Hàng đợi hồ sơ cuối kỳ</h2><p>HR theo dõi người phụ trách và chốt quy trình. Nguồn số liệu và nhận xét chuyên môn do quản lý chịu trách nhiệm.</p>
    <form className="filters" onSubmit={event => {event.preventDefault(); const data = new FormData(event.currentTarget); setFilters({q: String(data.get("q") ?? ""), department: String(data.get("department") ?? ""), manager: String(data.get("manager") ?? ""), state: String(data.get("state") ?? "")}); setPage(1);}} onReset={() => {setFilters({q: "", department: "", manager: "", state: ""}); setPage(1);}}>
      <label>Nhân viên<input name="q" maxLength={100} placeholder="Tên hoặc mã" /></label><label>Phòng ban<input name="department" maxLength={100} placeholder="Tên phòng ban" /></label><label>Quản lý phụ trách<input name="manager" maxLength={100} placeholder="Tên quản lý" /></label><label>Bước hiện tại<select name="state"><option value="">Tất cả</option>{Object.entries(stages).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label><button>Tìm hồ sơ</button><button className="secondary" type="reset">Bỏ lọc</button>
    </form>
    {query.isPending && <p role="status">Đang tải hàng đợi…</p>}{query.isError && <WorkError error={query.error} />}
    {!query.isError && query.data && <><div className="table-scroll" role="region" tabIndex={0} aria-label="Hồ sơ cuối kỳ trong phạm vi HR"><table><caption>{query.data.total} hồ sơ phù hợp</caption><thead><tr><th>Nhân viên</th><th>Phòng ban / quản lý</th><th>Bước hiện tại</th><th>Hạn phản hồi</th><th>Thao tác</th></tr></thead><tbody>{query.data.items.map(row => <tr key={row.participant_id}><td>{row.employee_code} · {row.display_name}</td><td>{row.department_name}<br />{row.manager_name}</td><td>{row.has_plan ? stages[row.status] : "Chưa có kế hoạch được thống nhất"}</td><td>{row.response_due_at ? new Date(row.response_due_at).toLocaleString("vi-VN") : "Chưa công bố"}</td><td><div className="row-actions">{row.has_plan && <Link className="action-link" href={`/employees/${row.employee_id}/performance?cycle_id=${id}`}>Xem kết quả & giải trình</Link>}{row.can_assign_feedback && <Link className="action-link" href={`/feedback-administration?participant_id=${row.participant_id}&cycle_id=${id}`}>Phân công phản hồi</Link>}</div></td></tr>)}</tbody></table></div>{!query.data.items.length && <p>Không có hồ sơ phù hợp bộ lọc.</p>}<Pagination page={page} total={query.data.total} pending={query.isFetching} onPage={setPage} /></>}
  </section>;
}
