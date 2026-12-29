"use client";

import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { RefreshIcon, SearchIcon, ShieldIcon } from "../../components/icons";
import { useAuth } from "../auth/auth-provider";
import Link from "../workspace/detail-link";
import {
  intelligenceApi,
  type RagCitation,
  type RagQueryResponse,
  type RagReindexResponse,
  type RagSourceType,
  type ScopeApplied,
} from "./api";

const ROLE_SCOPE_BADGE: Record<string, string> = {
  EMPLOYEE: "Phạm vi RBAC: SELF (Chỉ dữ liệu cá nhân)",
  MANAGER: "Phạm vi RBAC: TEAM (Nhóm trực thuộc)",
  HR: "Phạm vi RBAC: ALL (Toàn chu kỳ · Ẩn danh phản hồi < 3)",
  ADMIN: "Phạm vi RBAC: ALL (Toàn chu kỳ · Ẩn danh phản hồi < 3)",
};

const SOURCE_LABELS: Record<RagSourceType, string> = {
  work_plan: "Kế hoạch KPI",
  work_submission: "Bản nộp minh chứng",
  checkin: "Biên bản Check-in",
  feedback_summary: "Tổng hợp phản hồi 360°",
};

const QUICK_PROMPTS = [
  "Những công việc nào đang bị vướng hoặc có nguy cơ chậm tiến độ?",
  "Tổng hợp tiến độ check-in và minh chứng gần nhất trong phạm vi của tôi.",
];

export function resolveCitationHref(citation: RagCitation): string {
  const raw = citation.link.trim();
  if (!raw.startsWith("/") || raw.startsWith("//")) {
    return "/work-management";
  }
  if (raw.startsWith("/progress")) {
    const queryIdx = raw.indexOf("?");
    const qs = queryIdx >= 0 ? raw.slice(queryIdx + 1) : "";
    return qs ? `/work-management?tab=checkins&${qs}` : "/work-management";
  }
  return raw;
}

function ScopeLabel({ scope }: { scope: ScopeApplied }) {
  const map: Record<ScopeApplied, string> = {
    SELF: "SELF",
    TEAM: "TEAM",
    ALL: "ALL",
  };
  return <span className="badge active">Phạm vi áp dụng: {map[scope]}</span>;
}

export function RagPanel({ cycleId }: { cycleId?: string }) {
  const { user } = useAuth();
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<RagQueryResponse | null>(null);
  const [reindexResult, setReindexResult] = useState<RagReindexResponse | null>(null);

  const canReindex = !!user && ["HR", "MANAGER", "ADMIN"].includes(user.role);

  const queryMutation = useMutation({
    mutationFn: (text: string) =>
      intelligenceApi.queryRag({
        query: text,
        cycle_id: cycleId || null,
        limit: 5,
      }),
    onSuccess: (res) => {
      setAnswer(res);
    },
  });

  const reindexMutation = useMutation({
    mutationFn: () =>
      intelligenceApi.reindexRag(cycleId ? { cycle_id: cycleId } : {}),
    onSuccess: (res) => {
      setReindexResult(res);
    },
  });

  if (!user || !["HR", "MANAGER", "EMPLOYEE", "ADMIN"].includes(user.role)) {
    return null;
  }

  const submitQuery = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = question.trim();
    if (!cleaned || queryMutation.isPending) return;
    queryMutation.mutate(cleaned);
  };

  return (
    <div className="space-y-6" data-testid="rag-panel">
      <section className="auth-card wide" aria-labelledby="rag-panel-title">
        <div className="section-heading">
          <div>
            <p className="eyebrow">TRUY XUẤT CÓ KIỂM SOÁT QUYỀN (RBAC RAG)</p>
            <h2 id="rag-panel-title" className="inline-flex items-center gap-2">
              <SearchIcon size={18} />
              <span>Hỏi đáp RAG có trích dẫn</span>
            </h2>
            <p>
              Truy vấn vector pgvector lọc theo quyền vai trò ở tầng SQL trước khi tổng hợp câu trả lời tiếng Việt.
            </p>
          </div>
          <div className="row-actions">
            <span className="badge active inline-flex items-center gap-1" data-testid="rag-scope-badge">
              <ShieldIcon size={13} />
              <span>{ROLE_SCOPE_BADGE[user.role] ?? `Phạm vi RBAC: ${user.role}`}</span>
            </span>
            {canReindex && (
              <button
                type="button"
                className="secondary inline-flex items-center gap-1.5"
                data-testid="rag-reindex-btn"
                disabled={reindexMutation.isPending}
                onClick={() => reindexMutation.mutate()}
              >
                <RefreshIcon size={14} />
                <span>{reindexMutation.isPending ? "Đang lập chỉ mục…" : "Đồng bộ chỉ mục RAG"}</span>
              </button>
            )}
          </div>
        </div>

        {reindexMutation.isError && (
          <div className="feedback-error" role="alert">
            Không đồng bộ được chỉ mục RAG. Vui lòng kiểm tra dữ liệu chu kỳ và thử lại.
          </div>
        )}

        {reindexResult && (
          <p role="status" data-testid="rag-reindex-status">
            Đã lập chỉ mục {reindexResult.chunks_indexed} đoạn tri thức (chế độ{" "}
            {reindexResult.embedding_mode} · tổng hợp 360° hợp lệ:{" "}
            {reindexResult.feedback_summaries_included}, ẩn danh/bỏ qua:{" "}
            {reindexResult.feedback_summaries_suppressed}).
          </p>
        )}

        <form className="work-form" data-testid="rag-query-form" onSubmit={submitQuery}>
          <label htmlFor="rag-query-input">
            Câu hỏi phân tích dữ liệu (RBAC RAG)
            <textarea
              id="rag-query-input"
              rows={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ví dụ: Những công việc nào đang bị vướng hoặc chậm tiến độ?"
            />
          </label>

          <div className="row-actions">
            {QUICK_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                className="secondary"
                onClick={() => setQuestion(prompt)}
              >
                {prompt}
              </button>
            ))}
          </div>

          <div>
            <button
              type="submit"
              data-testid="rag-submit-btn"
              disabled={!question.trim() || queryMutation.isPending}
            >
              {queryMutation.isPending ? "Đang truy vấn RAG…" : "Hỏi AI (RAG)"}
            </button>
          </div>
        </form>

        {queryMutation.isError && (
          <div className="feedback-error" role="alert">
            Không thể truy vấn RAG lúc này. Hãy thử lại sau.
          </div>
        )}

        {answer && (
          <div className="ai-result" data-testid="rag-answer-card">
            <div className="row-actions">
              <ScopeLabel scope={answer.scope_applied} />
              <span className="badge">AI: {answer.ai_mode}</span>
              <span className="badge">Embedding: {answer.embedding_mode}</span>
            </div>

            <div className="inbox-card coaching-answer mt-3">
              <h3>Câu trả lời có căn cứ</h3>
              <p className="work-prose" data-testid="rag-answer-text">
                {answer.answer}
              </p>
            </div>

            <div className="mt-4" data-testid="rag-citations-list">
              <h3>Nguồn trích dẫn có kiểm chứng ({answer.citations.length})</h3>
              {answer.citations.length === 0 ? (
                <p className="help-text">
                  Không tìm thấy trích dẫn phù hợp trong phạm vi quyền hiện tại.
                </p>
              ) : (
                <div className="work-cards">
                  {answer.citations.map((citation, idx) => (
                    <article
                      className="work-card"
                      key={`${citation.source_type}-${citation.source_id}-${idx}`}
                      data-testid="rag-citation-item"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="work-badge">
                          {SOURCE_LABELS[citation.source_type]} ({citation.source_type})
                        </span>
                        <small>Độ khớp: {Math.round(citation.score * 100)}%</small>
                      </div>
                      <p className="mt-2 text-sm text-slate-700">{citation.snippet}</p>
                      <div className="mt-2">
                        <Link
                          href={resolveCitationHref(citation)}
                          data-testid="rag-citation-link"
                        >
                          Mở bản ghi gốc →
                        </Link>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
