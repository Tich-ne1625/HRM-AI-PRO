"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import {
  ActivityIcon,
  SearchIcon,
  SparklesIcon,
  UploadCloudIcon,
} from "../../components/icons";
import { useAuth } from "../auth/auth-provider";
import { coachingApi, type Anchor } from "../coaching/api";
import { CoachingPanel } from "../coaching/panel";
import { IngestionPanel } from "../intelligence/ingestion-panel";
import { RagPanel } from "../intelligence/rag-panel";
import { RiskPanel } from "../intelligence/risk-panel";
import { Pagination } from "../organization/shared";
import { WorkspaceDialog } from "../workspace/dialog";
import { SavedAIReports } from "./reports";

export type HubTab = "coaching" | "rag" | "risk" | "ingestion" | "advisory";

function parseHubTab(raw: string | null | undefined): HubTab {
  if (raw === "rag" || raw === "risk" || raw === "ingestion" || raw === "advisory" || raw === "coaching") {
    return raw;
  }
  return "coaching";
}

export function AIHub({ initialTab }: { initialTab?: string } = {}) {
  const { user } = useAuth();
  const [selectedTab, setSelectedTab] = useState<HubTab>(() => {
    if (initialTab) return parseHubTab(initialTab);
    if (typeof window !== "undefined") {
      return parseHubTab(new URLSearchParams(window.location.search).get("tab"));
    }
    return "coaching";
  });
  const [page, setPage] = useState(1);
  const [selectedAnchor, setSelectedAnchor] = useState<Anchor | null>(null);
  const [chosenContext, setChosenContext] = useState("");
  const canIngest = !!user && ["HR", "MANAGER"].includes(user.role);
  const tab: HubTab = selectedTab === "ingestion" && !canIngest ? "coaching" : selectedTab;
  const setTab = setSelectedTab;

  if (!user || !["HR", "MANAGER", "EMPLOYEE"].includes(user.role)) {
    return (
      <section className="auth-card">
        <h1>Trung tâm AI</h1>
        <p role="alert">Bạn không có quyền truy cập chức năng AI nhân sự.</p>
        <Link href="/dashboard">Về tổng quan</Link>
      </section>
    );
  }

  return (
    <div className="ai-hub">
      <section className="auth-card wide">
        <div className="section-heading">
          <div>
            <p className="eyebrow">TRÍ TUỆ NHÂN TẠO CÓ KIỂM CHỨNG</p>
            <h1>Trung tâm AI & Cố vấn</h1>
            <p>
              AI hỗ trợ phân tích điểm nghẽn công việc và diễn giải kết quả dựa trên nguồn đã xác minh;
              không tự chấm điểm hoặc thay thế quyết định nhân sự.
            </p>
          </div>
        </div>

        <div className="work-tabs" role="tablist" aria-label="Chế độ AI">
          <button
            type="button"
            role="tab"
            data-testid="ai-tab-coaching"
            aria-selected={tab === "coaching"}
            onClick={() => setTab("coaching")}
          >
            <SparklesIcon size={15} />
            <span>Cố vấn công việc theo ngữ cảnh</span>
          </button>
          <button
            type="button"
            role="tab"
            data-testid="ai-tab-rag"
            aria-selected={tab === "rag"}
            onClick={() => setTab("rag")}
          >
            <SearchIcon size={15} />
            <span>Hỏi đáp RAG có trích dẫn</span>
          </button>
          <button
            type="button"
            role="tab"
            data-testid="ai-tab-risk"
            aria-selected={tab === "risk"}
            onClick={() => setTab("risk")}
          >
            <ActivityIcon size={15} />
            <span>Dự báo rủi ro KPI (ML)</span>
          </button>
          {canIngest && (
            <button
              type="button"
              role="tab"
              data-testid="ai-tab-ingestion"
              aria-selected={tab === "ingestion"}
              onClick={() => setTab("ingestion")}
            >
              <UploadCloudIcon size={15} />
              <span>Đồng bộ dữ liệu KPI</span>
            </button>
          )}
          <button
            type="button"
            role="tab"
            data-testid="ai-tab-advisory"
            aria-selected={tab === "advisory"}
            onClick={() => setTab("advisory")}
          >
            <span>Báo cáo tư vấn tổng kết đã lưu</span>
          </button>
        </div>
      </section>

      {tab === "coaching" && (
        <CoachingHubSection
          userId={user.id}
          role={user.role}
          page={page}
          setPage={setPage}
          chosenContext={chosenContext}
          setChosenContext={setChosenContext}
          openAnchor={setSelectedAnchor}
        />
      )}
      {tab === "rag" && <RagPanel />}
      {tab === "risk" && <RiskPanel />}
      {tab === "ingestion" && canIngest && <IngestionPanel />}
      {tab === "advisory" && <SavedAIReports />}

      {selectedAnchor && (
        <WorkspaceDialog
          title="Cố vấn AI theo ngữ cảnh"
          variant="content"
          close={() => setSelectedAnchor(null)}
        >
          <CoachingPanel
            key={`${selectedAnchor.kind}:${selectedAnchor.id}`}
            anchor={selectedAnchor}
            back={() => setSelectedAnchor(null)}
            dirty={() => {}}
          />
        </WorkspaceDialog>
      )}
    </div>
  );
}

function CoachingHubSection({
  userId,
  role,
  page,
  setPage,
  chosenContext,
  setChosenContext,
  openAnchor,
}: {
  userId: string;
  role: string;
  page: number;
  setPage: (p: number) => void;
  chosenContext: string;
  setChosenContext: (v: string) => void;
  openAnchor: (a: Anchor) => void;
}) {
  const contextsQuery = useQuery({
    queryKey: ["coaching", userId, role, "contexts"],
    queryFn: coachingApi.contexts,
  });
  const threadsQuery = useQuery({
    queryKey: ["coaching", userId, role, "my-threads", page],
    queryFn: () => coachingApi.myThreads(page),
  });

  const contexts = contextsQuery.data?.contexts ?? [];
  const activeValue = chosenContext || (contexts[0] ? `${contexts[0].anchor_kind}:${contexts[0].anchor_id}` : "");
  const aiMode = contextsQuery.data?.ai_mode;

  const launchSelected = () => {
    const [kind, id] = activeValue.split(":");
    if (kind && id) {
      openAnchor({ kind: kind as Anchor["kind"], id });
    }
  };

  return (
    <>
      <section className="auth-card wide">
        <div className="section-heading">
          <div>
            <h2>Bắt đầu phiên Cố vấn AI mới</h2>
            <p>
              Chọn một kế hoạch, công việc đang vướng hoặc chu kỳ điều phối để hỏi AI kèm trích dẫn nguồn thật.
            </p>
          </div>
          {aiMode && (
            <span className={`badge ${aiMode !== "off" ? "active" : ""}`}>
              {aiMode === "gemini"
                ? "Gemini API đang bật"
                : aiMode === "demo_mock"
                  ? "Demo AI có căn cứ (Offline)"
                  : "AI chưa cấu hình"}
            </span>
          )}
        </div>

        {contextsQuery.isPending ? (
          <p role="status">Đang tải danh sách ngữ cảnh…</p>
        ) : contexts.length === 0 ? (
          <div className="empty-state">
            <p>Chưa có kế hoạch hoặc công việc thuộc chu kỳ quản lý theo tiến trình.</p>
            <Link href="/work-management">Mở Công việc & mục tiêu →</Link>
          </div>
        ) : (
          <div className="filters">
            <div>
              <label htmlFor="ai-hub-context">Ngữ cảnh phân tích</label>
              <select
                id="ai-hub-context"
                value={activeValue}
                onChange={(e) => setChosenContext(e.target.value)}
              >
                {contexts.map((c) => (
                  <option key={`${c.anchor_kind}:${c.anchor_id}`} value={`${c.anchor_kind}:${c.anchor_id}`}>
                    {c.title} · {c.subtitle}
                  </option>
                ))}
              </select>
            </div>
            <button type="button" onClick={launchSelected}>
              Mở Cố vấn AI
            </button>
          </div>
        )}
      </section>

      <section className="auth-card wide">
        <h2>Các phiên cố vấn riêng tư của bạn</h2>
        {threadsQuery.isPending && <p role="status">Đang tải lịch sử cố vấn…</p>}
        {threadsQuery.data && threadsQuery.data.items.length === 0 && (
          <div className="empty-state">
            <p>Bạn chưa tạo phiên cố vấn nào. Hãy chọn ngữ cảnh ở trên để bắt đầu hỏi AI.</p>
          </div>
        )}
        {threadsQuery.data && threadsQuery.data.items.length > 0 && (
          <>
            <div className="work-cards">
              {threadsQuery.data.items.map((item) => (
                <article className="work-card" key={item.id}>
                  <small>
                    {item.anchor_kind} · {item.cycle_name}
                  </small>
                  <h3>{item.title}</h3>
                  <p>
                    {item.turn_count} lượt hỏi · Tạo lúc{" "}
                    {new Date(item.created_at).toLocaleString("vi-VN")}
                  </p>
                  {item.latest_question && (
                    <p className="help-text">Câu hỏi gần nhất: &ldquo;{item.latest_question}&rdquo;</p>
                  )}
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => openAnchor({ kind: item.anchor_kind, id: item.anchor_id })}
                  >
                    Mở lại hội thoại →
                  </button>
                </article>
              ))}
            </div>
            <Pagination
              page={page}
              total={threadsQuery.data.total}
              pending={threadsQuery.isFetching}
              onPage={setPage}
            />
          </>
        )}
      </section>
    </>
  );
}
