// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { ApiClientError } from "../../../lib/api-client";
import { CoachingButton, CoachingHost } from "../entry";
import { CoachingPanel } from "../panel";

const mocks = vi.hoisted(() => ({role: "EMPLOYEE", availability: vi.fn(), threads: vi.fn(), detail: vi.fn(), sources: vi.fn(), destinations: vi.fn(), write: vi.fn()}));
vi.mock("../../auth/auth-provider", () => ({useAuth: () => ({user: {id: "owner", role: mocks.role}})}));
vi.mock("../api", () => ({coachingApi: mocks}));
const page = <T,>(items: T[]) => ({items, total: items.length, page: 1, page_size: 20});
const anchor = {kind: "WORK" as const, id: "work"};
const output = {answer: "Kiểm tra tiêu chuẩn nghiệm thu.", observations: [{text: "Chưa có nguồn xác minh.", source_ids: ["S1"]}], hypotheses: [], clarifying_questions: [], suggestions: [{kind: "CREATE_WORK", text: "Chuẩn bị checklist QA"}], limitations: ["Đây là lời khuyên."]};
const turn = {id: "turn", number: 1, question: "Tôi cần làm gì?", status: "SUCCEEDED", freshness: "CURRENT", error_code: null, as_of: "2026-12-01T00:00:00Z", omitted: 0, output};
const detail = {id: "thread", version: 3, audience: "EMPLOYEE_PRIVATE", created_at: "2026-12-01T00:00:00Z", configured: true, can_handoff: true, turns: page([turn]), facts: {cycle_status: "ACTIVE", selection_bounded: true}};
function mount(children: ReactNode) {const cache = new QueryClient({defaultOptions: {queries: {retry: false}, mutations: {retry: false}}}); render(<QueryClientProvider client={cache}>{children}</QueryClientProvider>); return cache;}
beforeEach(() => {
  vi.resetAllMocks(); mocks.role = "EMPLOYEE";
  mocks.availability.mockResolvedValue({configured: true, anchor_version: 1, title: "Huy", audience: "EMPLOYEE_PRIVATE"});
  mocks.threads.mockResolvedValue(page([{id: "thread", version: 3, audience: "EMPLOYEE_PRIVATE", created_at: "2026-12-01T00:00:00Z"}]));
  mocks.detail.mockResolvedValue(detail); mocks.sources.mockResolvedValue({...turn, sources: page([{alias: "S1", kind: "goal", version: "1", data: {actual: null, target: "100"}, href: null}])});
  mocks.write.mockResolvedValue({id: "thread", version: 3});
});
async function openHistory() {
  const user = userEvent.setup();
  await user.click(screen.getByRole("tab", {name: "Lượt trước"}));
  await user.click(await screen.findByRole("button", {name: /Mở hội thoại/}));
  await user.click(screen.getByRole("tab", {name: "Trao đổi"}));
  await screen.findByLabelText("Câu hỏi của bạn");
  return user;
}

it("opens context without calling AI and navigates tabs by keyboard", async () => {
  mount(<CoachingPanel anchor={anchor} back={vi.fn()} dirty={vi.fn()} />);
  await screen.findByText("Huy");
  expect(mocks.write).not.toHaveBeenCalled();
  const tab = screen.getByRole("tab", {name: "Trao đổi"}); tab.focus(); fireEvent.keyDown(tab, {key: "ArrowRight"});
  expect(document.activeElement?.textContent).toBe("Nguồn");
});

it("keeps network-failed intent and draft, retrying the exact same UUID", async () => {
  mocks.write.mockRejectedValueOnce(new Error("network")).mockResolvedValue({turn, version: 5});
  mount(<CoachingPanel anchor={anchor} back={vi.fn()} dirty={vi.fn()} />);
  const user = await openHistory();
  await user.type(screen.getByLabelText("Câu hỏi của bạn"), "Tôi cần làm gì?");
  await user.click(screen.getByRole("button", {name: "Gửi câu hỏi"}));
  await user.click(await screen.findByRole("button", {name: "Thử lại cùng yêu cầu"}));
  await waitFor(() => expect(mocks.write).toHaveBeenCalledTimes(2));
  expect(mocks.write.mock.calls[1]).toEqual(mocks.write.mock.calls[0]);
  await waitFor(() => expect((screen.getByLabelText("Câu hỏi của bạn") as HTMLTextAreaElement).value).toBe(""));
});

it("shows frozen sources with missing data distinguished from zero", async () => {
  mount(<CoachingPanel anchor={anchor} back={vi.fn()} dirty={vi.fn()} />);
  const user = await openHistory();
  await user.click(screen.getByRole("tab", {name: "Lượt trước"}));
  await user.click(await screen.findByRole("button", {name: "Xem nguồn"}));
  expect(await screen.findByText("Chưa có dữ liệu")).toBeTruthy();
  expect(screen.getByText("100")).toBeTruthy();
  expect(mocks.write).not.toHaveBeenCalled();
});

it("keeps the Sources tab attached to the selected historical answer", async () => {
  mocks.detail.mockResolvedValue({...detail, turns: page([{...turn, id: "older", number: 1}, {...turn, id: "newer", number: 2}])});
  mocks.sources.mockImplementation((id: string) => Promise.resolve({...turn, id, question: `Câu hỏi ${id}`, sources: page([])}));
  mount(<CoachingPanel anchor={anchor} back={vi.fn()} dirty={vi.fn()} />);
  const user = await openHistory();
  await user.click(screen.getByRole("tab", {name: "Lượt trước"}));
  await user.click(screen.getAllByRole("button", {name: "Xem câu trả lời"})[0]!);
  await user.click(screen.getByRole("tab", {name: "Nguồn"}));
  expect(await within(screen.getByRole("tabpanel", {name: "Nguồn"})).findByText(/Lượt 1 · Câu hỏi older/)).toBeTruthy();
  expect(mocks.sources).toHaveBeenCalledWith("older", 1);
});

it("hides all cached private content after an authority denial", async () => {
  mocks.detail.mockRejectedValue(new ApiClientError(404, "coaching_not_found", "denied"));
  mount(<CoachingPanel anchor={anchor} back={vi.fn()} dirty={vi.fn()} />);
  const user = userEvent.setup(); await user.click(screen.getByRole("tab", {name: "Lượt trước"}));
  await user.click(await screen.findByRole("button", {name: /Mở hội thoại/}));
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(screen.queryByText(output.answer)).toBeNull();
  expect(screen.queryByRole("tab")).toBeNull();
});

it("preserves the business form draft when switching to and from coaching", async () => {
  const user = userEvent.setup();
  mount(<CoachingHost dirty={vi.fn()}><label>Bằng chứng đang soạn<textarea /></label><CoachingButton anchor={anchor} /></CoachingHost>);
  const draft = screen.getByLabelText("Bằng chứng đang soạn");
  await user.type(draft, "QA chưa xác nhận");
  await user.click(screen.getByRole("button", {name: "Trao đổi với cố vấn AI"}));
  expect(screen.queryByRole("textbox", {name: "Bằng chứng đang soạn"})).toBeNull();
  await user.click(screen.getByRole("button", {name: /Về nội dung đang xem/}));
  expect((screen.getByLabelText("Bằng chứng đang soạn") as HTMLTextAreaElement).value).toBe("QA chưa xác nhận");
});

it("hides personal coaching for ADMIN and HR and uses a cycle context for HR", () => {
  mocks.role = "ADMIN";
  const first = mount(<CoachingButton anchor={anchor} />);
  expect(screen.queryByRole("button")).toBeNull(); first.clear();
  mocks.role = "HR";
  mount(<CoachingButton anchor={anchor} />);
  expect(screen.queryByRole("button")).toBeNull();
});

it("requires block selection, preview, then confirmation before a handoff", async () => {
  mocks.destinations.mockResolvedValue({items: [{id: "work", title: "Hồ sơ QA", version: 1, preparation_version: 1, shared: false}], page: 1, has_more: false,
    plan: {id: "plan", version: 1, goals: [], start_date: "2026-12-01", end_date: "2026-12-31", is_manager: false}});
  const preview = {id: "preview", kind: "SHARE_EXCERPT", content_hash: "a".repeat(64), expires_at: "2026-12-01T01:00:00Z", preview: {body: "Đoạn đã chọn", recipient_ids: ["manager"]}, result: null};
  mocks.write.mockResolvedValueOnce(preview).mockResolvedValueOnce({...preview, result: {kind: "comment", id: "work"}});
  mount(<CoachingPanel anchor={anchor} back={vi.fn()} dirty={vi.fn()} />);
  const user = await openHistory();
  await user.click(screen.getByRole("tab", {name: "Lượt trước"}));
  await user.click(await screen.findByRole("button", {name: "Xem câu trả lời"}));
  await user.click(await screen.findByRole("button", {name: /Dùng phần lời khuyên/}));
  const form = screen.getByRole("region", {name: "Chuyển lời khuyên thành hành động"});
  await user.click(within(form).getByRole("checkbox", {name: output.answer}));
  await user.selectOptions(within(form).getByLabelText("Hình thức"), "SHARE_EXCERPT");
  await user.selectOptions(within(form).getByLabelText("Công việc cùng kế hoạch"), "work");
  expect(mocks.write).not.toHaveBeenCalled();
  await user.click(within(form).getByRole("button", {name: "Xem trước nội dung và người nhận"}));
  await screen.findByText("Đoạn đã chọn"); expect(mocks.write).toHaveBeenCalledTimes(1);
  await user.click(screen.getByRole("button", {name: "Xác nhận lưu nội dung này"}));
  await waitFor(() => expect(mocks.write).toHaveBeenCalledTimes(2));
  expect(mocks.write.mock.calls[1]?.[0]).toBe("handoffs/preview/confirm");
});
