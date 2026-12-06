"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useWorkCommand, WorkError } from "../work-management/workspace";
import { settlementApi } from "./api";

export function CloseContinuousCycle({id}: {id: string}) {
  const query = useQuery({queryKey: ["settlements", "closure", id], queryFn: () => settlementApi.closure(id)});
  const [confirm, setConfirm] = useState(false);
  const mutation = useWorkCommand(() => {setConfirm(false); void query.refetch();});
  if (query.isPending) return <p>Đang kiểm tra hồ sơ cuối kỳ…</p>;
  if (query.isError) return <WorkError error={query.error} />;
  const row = query.data;
  return <section className="confirmation"><h2>Đóng kỳ CONTINUOUS</h2><p>{row.scored}/{row.participant_count} hồ sơ đã chốt có điểm; {row.insufficient_data} hồ sơ không đủ dữ liệu, không có điểm tổng. Còn {row.issue_count} hồ sơ chưa đủ điều kiện đóng kỳ.</p>
    {row.can_close && <button className="secondary" onClick={() => setConfirm(true)}>Kiểm tra và đóng kỳ</button>}
    {confirm && <div role="group" aria-label="Xác nhận đóng kỳ"><p>Kỳ sẽ chuyển sang chỉ đọc, gồm cả các hồ sơ đã chốt không có điểm. Không sửa lại hồ sơ ở bước này.</p><button disabled={mutation.isPending} onClick={() => mutation.mutate({path: `/api/v1/settlements/cycles/${id}/close`, body: {expected_version: row.version, body: "HR kiểm tra các hồ sơ đã chốt và xác nhận đóng kỳ"}})}>Xác nhận đóng kỳ</button><button className="secondary" disabled={mutation.isPending} onClick={() => setConfirm(false)}>Hủy</button></div>}
    {mutation.isError && <WorkError error={mutation.error} />}
  </section>;
}
