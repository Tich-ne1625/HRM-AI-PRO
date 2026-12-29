"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  PlayIcon,
  RefreshIcon,
  SparklesIcon,
} from "../../components/icons";
import { resetApiSession } from "../../lib/api-client";
import { useAuth } from "../auth/auth-provider";
import { demoApi } from "./api";

interface WalkthroughStep {
  id: string;
  step: string;
  role: string;
  email: string;
  title: string;
  summary: string;
  href: string;
  actionHint: string;
}

const STEPS: WalkthroughStep[] = [
  {
    id: "step-1",
    step: "Bước 1",
    role: "HR · Minh Anh",
    email: "hr.demo@example.com",
    title: "Tổng quan tiến trình & Phân công phản hồi 360°",
    summary:
      "Xem lộ trình 5 bước của chu kỳ Quý 4 đang hoạt động, kiểm tra các kế hoạch đã thống nhất và phân công phản hồi đồng nghiệp hàng loạt.",
    href: "/dashboard",
    actionHint: "Vào Tổng quan → thử mở Phân công phản hồi hoặc Theo dõi kế hoạch.",
  },
  {
    id: "step-2",
    step: "Bước 2",
    role: "Nhân viên · Phạm Thanh Bình",
    email: "binh.demo@example.com",
    title: "Tháo gỡ việc bị vướng bằng Cố vấn AI & Xin gia hạn",
    summary:
      "Bình có 1 công việc đang bị vướng quyền hạ tầng, 1 đề nghị gia hạn chờ duyệt và 1 phiên Cố vấn AI có trích dẫn nguồn thật.",
    href: "/work-management",
    actionHint: "Mở công việc bị vướng → bấm Trao đổi với cố vấn AI → chuyển gợi ý thành hành động.",
  },
  {
    id: "step-3",
    step: "Bước 3",
    role: "Quản lý · Nguyễn Lan",
    email: "manager.demo@example.com",
    title: "Nghiệm thu bằng chứng & Xác minh số đo KPI",
    summary:
      "Duyệt bản nộp của An, xác minh số đo KPI đang chờ (từ 6 lên 9 hạng mục) và duyệt đề nghị gia hạn cho Bình.",
    href: "/work-management?tab=measurements",
    actionHint: "Xác minh số đo đang chờ để thấy tiến độ KPI cập nhật tức thì kèm lịch sử.",
  },
  {
    id: "step-4",
    step: "Bước 4",
    role: "Nhân viên · Hoàng Mai Chi",
    email: "chi.demo@example.com",
    title: "Đồng thuận điều chỉnh mục tiêu KPI & Check-in 1-1",
    summary:
      "Xem đề nghị tăng chỉ tiêu KPI của quản lý, xem trước tác động điểm số rồi chấp nhận đồng thuận.",
    href: "/work-management?tab=plans",
    actionHint: "Mở kế hoạch Quý 4 của Chi → xem phần Điều chỉnh mục tiêu KPI.",
  },
  {
    id: "step-5",
    step: "Bước 5",
    role: "HR & Quản lý",
    email: "hr.demo@example.com",
    title: "Kết quả cuối kỳ có căn cứ & Trung tâm AI",
    summary:
      "Xem chu kỳ Quý 3 đã chốt hoàn chỉnh cùng điểm tổng hợp, căn cứ đối soát và mở Trung tâm AI để đặt câu hỏi điều phối.",
    href: "/review-cycles",
    actionHint: "Mở chu kỳ Q3 đã đóng hoặc Q4 → thử kết thúc vòng đời đánh giá.",
  },
];

export function DemoWalkthrough() {
  const { user } = useAuth();
  const cache = useQueryClient();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [done, setDone] = useState<string[]>([]);
  const [confirmReset, setConfirmReset] = useState(false);

  const statusQuery = useQuery({
    queryKey: ["demo", "status"],
    queryFn: demoApi.status,
    staleTime: 30_000,
    retry: false,
  });

  const goMutation = useMutation({
    mutationFn: async (item: WalkthroughStep) => {
      if (user?.email !== item.email) {
        resetApiSession();
        const nextUser = await demoApi.switchAccount(item.email);
        resetApiSession();
        cache.setQueryData(["auth", "me"], nextUser);
        cache.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth" });
      }
      return item;
    },
    onSuccess: async (item) => {
      setDone((prev) => (prev.includes(item.id) ? prev : [...prev, item.id]));
      await cache.invalidateQueries({ queryKey: ["demo", "status"] });
      setOpen(false);
      router.push(item.href);
    },
  });

  const resetMutation = useMutation({
    mutationFn: demoApi.reset,
    onSuccess: async () => {
      resetApiSession();
      cache.setQueryData(["auth", "me"], null);
      cache.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth" });
      setDone([]);
      setConfirmReset(false);
      setOpen(false);
      router.push("/login");
    },
  });

  if (!statusQuery.data?.demo_mode || !user) return null;

  return (
    <div className="demo-walkthrough">
      {!open && (
        <button
          type="button"
          className="demo-guide-fab"
          onClick={() => setOpen(true)}
          aria-label="Mở kịch bản hướng dẫn demo 5 bước"
        >
          <PlayIcon size={15} />
          <span>Kịch bản Demo ({done.length}/{STEPS.length})</span>
        </button>
      )}

      {open && (
        <aside className="demo-guide-drawer" aria-label="Kịch bản trình diễn InsightHR">
          <header className="demo-guide-header">
            <div>
              <p className="eyebrow">HƯỚNG DẪN THUYẾT TRÌNH 5 PHÚT</p>
              <h2>Kịch bản Demo cốt lõi</h2>
            </div>
            <button
              type="button"
              className="secondary"
              onClick={() => setOpen(false)}
              aria-label="Đóng hướng dẫn demo"
            >
              ×
            </button>
          </header>

          <p className="demo-guide-intro">
            Bấm <strong>Đi tới bước này</strong> để tự động chuyển đúng vai trò và mở đúng màn
            hình thao tác.
          </p>

          <ol className="demo-guide-list">
            {STEPS.map((item) => {
              const isDone = done.includes(item.id);
              const isCurrentRole = user.email === item.email;
              return (
                <li key={item.id} className={`demo-guide-step ${isDone ? "is-done" : ""}`}>
                  <div className="demo-guide-step-head">
                    <span className="demo-step-pill">
                      {isDone ? <CheckCircleIcon size={14} /> : <SparklesIcon size={14} />}
                      {item.step} · {item.role}
                    </span>
                    {isCurrentRole && <span className="badge active">Đúng vai trò</span>}
                  </div>
                  <h3>{item.title}</h3>
                  <p>{item.summary}</p>
                  <small>{item.actionHint}</small>
                  <div className="demo-guide-actions">
                    <button
                      type="button"
                      disabled={goMutation.isPending}
                      onClick={() => goMutation.mutate(item)}
                    >
                      <span>{goMutation.isPending ? "Đang chuyển…" : "Đi tới bước này"}</span>
                      <ArrowRightIcon size={15} />
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      onClick={() =>
                        setDone((prev) =>
                          prev.includes(item.id)
                            ? prev.filter((id) => id !== item.id)
                            : [...prev, item.id],
                        )
                      }
                    >
                      {isDone ? "Bỏ đánh dấu" : "Đánh dấu xong"}
                    </button>
                  </div>
                </li>
              );
            })}
          </ol>

          <footer className="demo-guide-footer">
            {!confirmReset ? (
              <button
                type="button"
                className="secondary"
                onClick={() => setConfirmReset(true)}
              >
                <RefreshIcon size={15} />
                <span>Khôi phục dữ liệu Demo ban đầu</span>
              </button>
            ) : (
              <div className="confirmation" role="alert">
                <p>Đặt lại toàn bộ dữ liệu demo về trạng thái sạch ban đầu?</p>
                <div className="row-actions">
                  <button
                    type="button"
                    disabled={resetMutation.isPending}
                    onClick={() => resetMutation.mutate()}
                  >
                    {resetMutation.isPending ? "Đang khôi phục…" : "Xác nhận khôi phục"}
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => setConfirmReset(false)}
                  >
                    Hủy
                  </button>
                </div>
              </div>
            )}
          </footer>
        </aside>
      )}
    </div>
  );
}
