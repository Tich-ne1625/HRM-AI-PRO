// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CoachingPanel } from "../panel";

const mocks = vi.hoisted(() => ({
  availability: vi.fn(),
  threads: vi.fn(),
  detail: vi.fn(),
  sources: vi.fn(),
  write: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "owner", role: "EMPLOYEE" } }),
}));

vi.mock("../api", () => ({ coachingApi: mocks }));

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <CoachingPanel anchor={{ kind: "PLAN", id: "p1" }} back={vi.fn()} dirty={vi.fn()} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
});

describe("CoachingPanel extra coverage", () => {
  it("shows unconfigured Gemini warning and loads previous threads + rich sources", async () => {
    mocks.availability.mockResolvedValue({
      configured: false,
      anchor_version: 1,
      title: "Kế hoạch Q4",
      audience: "EMPLOYEE",
    });
    mocks.threads.mockResolvedValue({
      items: [{ id: "t-old", version: 2, audience: "EMPLOYEE", created_at: "2026-11-20T08:00:00Z" }],
      total: 1,
      page: 1,
      page_size: 20,
    });
    mocks.detail.mockResolvedValue({
      id: "t-old",
      version: 2,
      audience: "EMPLOYEE",
      created_at: "2026-11-20T08:00:00Z",
      configured: false,
      can_handoff: false,
      facts: { cycle_status: "ACTIVE", selection_bounded: true },
      turns: {
        items: [
          {
            id: "turn-1",
            number: 1,
            question: "Cần làm gì?",
            status: "FAILED",
            error_code: "provider_timeout",
            freshness: "RESTRICTED",
            as_of: "2026-11-20T08:00:00Z",
            omitted: 1,
            output: null,
          },
        ],
        total: 1,
        page: 1,
        page_size: 20,
      },
    });
    mocks.sources.mockResolvedValue({
      id: "turn-1",
      number: 1,
      question: "Cần làm gì?",
      status: "FAILED",
      error_code: "provider_timeout",
      freshness: "RESTRICTED",
      as_of: "2026-11-20T08:00:00Z",
      omitted: 1,
      output: null,
      sources: {
        items: [
          {
            alias: "S1",
            kind: "plan",
            version: "12345678901234567890",
            href: "/work-management?plan=p1",
            data: {
              status: "APPROVED",
              blocked: false,
              milestones: ["M1"],
              counts: { work: 2 },
              actual: null,
            },
          },
        ],
        total: 1,
        page: 1,
        page_size: 20,
      },
    });

    const user = userEvent.setup();
    mount();

    expect(await screen.findByText(/Chưa cấu hình Gemini/)).toBeTruthy();

    await user.click(screen.getByRole("tab", { name: "Lượt trước" }));
    await user.click(await screen.findByRole("button", { name: /Mở hội thoại/ }));
    await waitFor(() => expect(mocks.detail).toHaveBeenCalledWith("t-old", 1));

    await user.click(await screen.findByRole("button", { name: "Xem câu trả lời" }));
    expect(await screen.findByText(/Quyền đối với nguồn đã thay đổi/)).toBeTruthy();
    expect(screen.getByText(/Một số nguồn không được đưa vào/)).toBeTruthy();

    await user.click(screen.getByRole("tab", { name: "Nguồn" }));
    expect(await screen.findByText(/Nguồn đã bị thu hồi/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Mở dữ liệu hiện hành ở tab mới" })).toBeTruthy();
  });
});
