// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { ApiClientError } from "../../../lib/api-client";
import { DetailContext } from "../../workspace/detail-context";
import { SettlementReport } from "../report";
import type { Settlement } from "../api";

const mocks = vi.hoisted(() => ({
  role: "MANAGER",
  row: null as Settlement | null,
  employee: vi.fn(),
  write: vi.fn(),
  measurement: vi.fn(),
  demoStatus: vi.fn(),
  advanceCycle: vi.fn(),
}));
vi.mock("../../auth/auth-provider", () => ({useAuth: () => ({user: {id: "viewer", role: mocks.role}})}));
vi.mock("../api", () => ({settlementApi: {employee: mocks.employee}}));
vi.mock("../../demo/api", () => ({
  demoApi: {status: mocks.demoStatus, advanceCycle: mocks.advanceCycle},
}));
vi.mock("../../work-management/api", async original => {
  const actual = await original<typeof import("../../work-management/api")>();
  return {...actual, workApi: {...actual.workApi, write: mocks.write}};
});
vi.mock("../../progress/api", async original => {
  const actual = await original<typeof import("../../progress/api")>();
  return {...actual, progressApi: {...actual.progressApi, measurement: mocks.measurement}};
});
const score = {kpi_score: "10.00", feedback_score: "80.00", final_score: "31.00", items: []};
const evidence = {algorithm: "continuous-1", policy: {kpi_weight: "70", feedback_weight: "30", kpi_cap: "100"}, issues: [], feedback_count: 2};
const publication = {id: "publication", number: 1, body: "Verified performance reasoning", outcome: "SCORED" as const, result: score, content_hash: "frozen", created_at: "2026-12-05T00:00:00Z", evidence};
const initial: Settlement = {participant_id: "participant", plan_id: "plan", display_name: "Lan", cycle_id: "cycle", cycle_name: "Kỳ liên tục", cycle_version: 3, cycle_status: "ACTIVE", version: 0, status: "PREPARING", response_due_at: null, finalized_at: null,
  actions: ["publish", "request_case", "dispose"], pending_questions: 0, can_publish: true,
  schedule: {timezone: "Asia/Ho_Chi_Minh", input_cutoff_at: "2026-12-03T00:00:00Z", verification_due_at: "2026-12-04T00:00:00Z", response_due_at: "2026-12-09T00:00:00Z"},
  preview: {hash: "preview", known_at: "2026-12-05T00:00:00Z", result: score, evidence}, publication: null,
  history: [], discussions: [], discussion_count: 0, page: 1, cases: [], acknowledged: false, has_dissent: false,
  history_total: 0, case_events: [], case_event_count: 0};
function mount(registerGuard?: (guard: () => boolean) => () => void) {
  const cache = new QueryClient({defaultOptions: {queries: {retry: false}, mutations: {retry: false}}});
  render(<QueryClientProvider client={cache}><DetailContext value={{open: vi.fn(), close: vi.fn(), active: true, registerGuard}}><SettlementReport employeeId="employee" cycleId="cycle" /></DetailContext></QueryClientProvider>);
  return cache;
}
beforeEach(() => {
  vi.resetAllMocks(); mocks.role = "MANAGER"; mocks.row = structuredClone(initial);
  mocks.employee.mockImplementation(async () => structuredClone(mocks.row));
  mocks.write.mockImplementation(async () => {mocks.row = {...mocks.row!, version: 2, status: "PUBLISHED", publication, response_due_at: "2026-12-09T00:00:00Z"}; return mocks.row;});
  mocks.demoStatus.mockResolvedValue({demo_mode: false, ai_mode: "off", accounts: []});
  mocks.advanceCycle.mockResolvedValue({cycle_id: "cycle", stage: "VERIFICATION_DUE"});
});

it("does not load business records for ADMIN", () => {
  mocks.role = "ADMIN"; mount();
  expect(screen.getByRole("alert")).toBeTruthy(); expect(mocks.employee).not.toHaveBeenCalled();
});

it("requires a concrete preview and confirmation before manager publication", async () => {
  const user = userEvent.setup(); mount(); await screen.findByText("Lan");
  await user.type(screen.getByLabelText("Nhận xét chuyên môn và giải thích kết quả"), "Verified explanation");
  await user.click(screen.getByRole("button", {name: "Xem trước công bố"}));
  const confirm = screen.getByRole("group", {name: "Xác nhận kết quả cuối kỳ"});
  expect(within(confirm).getByText("Verified explanation")).toBeTruthy(); expect(mocks.write).not.toHaveBeenCalled();
  await user.click(within(confirm).getByRole("button", {name: "Xác nhận công bố"}));
  await waitFor(() => expect(mocks.write).toHaveBeenCalledTimes(1));
  expect(mocks.write.mock.calls[0]![0]).toBe("/api/v1/settlements/participants/participant/publish");
  expect(mocks.write.mock.calls[0]![1]).toMatchObject({expected_version: 0, expected_hash: "preview", outcome: "SCORED", body: "Verified explanation"});
});

it("retains draft text and the request UUID after a lost response", async () => {
  mocks.write.mockRejectedValue(new Error("offline")); const user = userEvent.setup(); mount(); await screen.findByText("Lan");
  await user.type(screen.getByLabelText("Nhận xét chuyên môn và giải thích kết quả"), "Keep this draft");
  await user.click(screen.getByRole("button", {name: "Xem trước công bố"}));
  await user.click(screen.getByRole("button", {name: "Xác nhận công bố"}));
  await screen.findByRole("alert");
  expect((screen.getByLabelText("Nhận xét chuyên môn và giải thích kết quả") as HTMLTextAreaElement).value).toBe("Keep this draft");
  await user.click(screen.getByRole("button", {name: "Xác nhận công bố"}));
  await waitFor(() => expect(mocks.write).toHaveBeenCalledTimes(2));
  expect(mocks.write.mock.calls[0]![1].client_request_id).toBe(mocks.write.mock.calls[1]![1].client_request_id);
});

it("discards the confirmation when server evidence changes while retaining the draft", async () => {
  const user = userEvent.setup(); mount(); await screen.findByText("Lan");
  await user.type(screen.getByLabelText("Nhận xét chuyên môn và giải thích kết quả"), "Please preserve");
  await user.click(screen.getByRole("button", {name: "Xem trước công bố"}));
  mocks.row = {...mocks.row!, preview: {...mocks.row!.preview!, hash: "changed"}};
  await user.click(screen.getByRole("button", {name: "Kiểm tra trạng thái mới"}));
  await waitFor(() => expect(screen.queryByRole("button", {name: "Xác nhận công bố"})).toBeNull());
  expect((screen.getByLabelText("Nhận xét chuyên môn và giải thích kết quả") as HTMLTextAreaElement).value).toBe("Please preserve");
});

it("shows employee response controls without publishing or finalizing controls", async () => {
  mocks.role = "EMPLOYEE"; mocks.row = {...initial, status: "PUBLISHED", publication, actions: ["acknowledge", "question", "dissent", "publish", "finalize"]};
  const user = userEvent.setup(); mount(); await screen.findByText("Lan");
  expect(screen.getByRole("button", {name: "Đã đọc kết quả"})).toBeTruthy();
  expect(screen.queryByRole("button", {name: "Xem trước công bố"})).toBeNull();
  expect(screen.queryByRole("button", {name: "Kiểm tra để chốt hồ sơ"})).toBeNull();
  await user.click(screen.getByRole("button", {name: "Giải trình & lịch sử"}));
  await user.type(screen.getByLabelText("Nội dung giải trình hoặc phản hồi"), "My explanation");
  await user.click(screen.getByRole("button", {name: "Ghi ý kiến khác"}));
  await waitFor(() => expect(mocks.write).toHaveBeenCalledTimes(1));
  expect(mocks.write.mock.calls[0]![1]).toMatchObject({kind: "DISSENT", publication_id: "publication", body: "My explanation"});
});

it("keeps HR organization and finalization separate from manager publication", async () => {
  mocks.role = "HR"; mocks.row = {...initial, preview: null, status: "PUBLISHED", publication, actions: ["finalize", "publish", "dispose", "request_case"]};
  mount(); await screen.findByText("Lan");
  expect(screen.getByRole("button", {name: "Kiểm tra để chốt hồ sơ"})).toBeTruthy();
  expect(screen.queryByRole("button", {name: "Xem trước công bố"})).toBeNull();
  expect(screen.queryByLabelText("Nhận xét chuyên môn và giải thích kết quả")).toBeNull();
});

it("removes cached business content when current access is rejected", async () => {
  const cache = mount(); await screen.findByText("Lan");
  mocks.employee.mockRejectedValue(new ApiClientError(403, "forbidden", "revoked"));
  await act(async () => {await cache.invalidateQueries({queryKey: ["settlements"]});});
  await screen.findByRole("alert"); expect(screen.queryByText("Lan")).toBeNull();
});

it("registers a close guard for unsent text", async () => {
  let guard = () => true;
  const register = vi.fn((next: () => boolean) => {guard = next; return () => {};});
  vi.spyOn(window, "confirm").mockReturnValue(false);
  const user = userEvent.setup(); mount(register); await screen.findByText("Lan");
  await user.type(screen.getByLabelText("Nhận xét chuyên môn và giải thích kết quả"), "Unsent review");
  expect(guard()).toBe(false); expect(window.confirm).toHaveBeenCalled();
});

it("shows the employee why a source was excluded without offering manager actions", async () => {
  mocks.role = "EMPLOYEE";
  const excluded = {measurement_id: "source", revision_id: "rev", source_key: "CASE-102", status: "SUBMITTED", suspended: false, retired: false, disposition: "Correction lacks confirmation; retain the earlier verified source"};
  mocks.row = {...initial, publication: {...publication, evidence: {...evidence, excluded_sources: [excluded]}}, actions: ["question"]};
  const user = userEvent.setup(); mount(); await screen.findByText("Lan");
  await user.click(screen.getByRole("button", {name: "Căn cứ"}));
  expect(screen.getByText("CASE-102")).toBeTruthy();
  expect(screen.getByText(excluded.disposition)).toBeTruthy();
  expect(screen.queryByRole("button", {name: "Ghi quyết định đối soát"})).toBeNull();
});

it("lets MANAGER advance cycle to VERIFICATION_DUE in demo mode when publish is locked", async () => {
  mocks.role = "MANAGER";
  mocks.demoStatus.mockResolvedValue({demo_mode: true, ai_mode: "demo_mock", accounts: []});
  mocks.row = {...initial, can_publish: false};
  const user = userEvent.setup(); mount();
  const advanceBtn = await screen.findByRole("button", {name: "Demo: Mở khóa công bố ngay"});
  expect(screen.queryByRole("button", {name: "Demo: Qua hạn 72h để chốt ngay"})).toBeNull();
  await user.click(advanceBtn);
  await waitFor(() => expect(mocks.advanceCycle).toHaveBeenCalledWith("cycle", "VERIFICATION_DUE"));
  await waitFor(() => expect(mocks.employee).toHaveBeenCalledTimes(2));
});

it("lets HR advance cycle to RESPONSE_DUE in demo mode when publication exists", async () => {
  mocks.role = "HR";
  mocks.demoStatus.mockResolvedValue({demo_mode: true, ai_mode: "demo_mock", accounts: []});
  mocks.advanceCycle.mockResolvedValue({cycle_id: "cycle", stage: "RESPONSE_DUE"});
  mocks.row = {...initial, status: "PUBLISHED", publication, actions: ["finalize"]};
  const user = userEvent.setup(); mount();
  const advanceBtn = await screen.findByRole("button", {name: "Demo: Qua hạn 72h để chốt ngay"});
  expect(screen.queryByRole("button", {name: "Demo: Mở khóa công bố ngay"})).toBeNull();
  await user.click(advanceBtn);
  await waitFor(() => expect(mocks.advanceCycle).toHaveBeenCalledWith("cycle", "RESPONSE_DUE"));
  await waitFor(() => expect(mocks.employee).toHaveBeenCalledTimes(2));
});

it.each([
  {label: "demo_mode disabled", demoMode: false, role: "MANAGER", overrides: {can_publish: false}},
  {label: "EMPLOYEE role", demoMode: true, role: "EMPLOYEE", overrides: {can_publish: false, status: "PUBLISHED", publication, actions: ["acknowledge"]}},
  {label: "FINALIZED settlement", demoMode: true, role: "HR", overrides: {status: "FINALIZED", publication, actions: []}},
  {label: "CLOSED cycle", demoMode: true, role: "MANAGER", overrides: {cycle_status: "CLOSED", can_publish: false}},
])("hides demo timeline buttons for $label", async ({demoMode, role, overrides}) => {
  mocks.role = role;
  mocks.demoStatus.mockResolvedValue({demo_mode: demoMode, ai_mode: demoMode ? "demo_mock" : "off", accounts: []});
  mocks.row = {...initial, ...overrides};
  mount();
  await screen.findByText("Lan");
  expect(screen.queryByRole("button", {name: "Demo: Mở khóa công bố ngay"})).toBeNull();
  expect(screen.queryByRole("button", {name: "Demo: Qua hạn 72h để chốt ngay"})).toBeNull();
});

it("renders evidence goals, source details, dispositions, case requests, and HR case decisions", async () => {
  mocks.measurement.mockResolvedValue({
    id: "m-1",
    selected_revision: {number: 1, kind: "VALUE", payload: {body: "Bằng chứng đính kèm", url: "https://example.com/doc"}},
  });
  const richEvidence = {
    ...evidence,
    issues: [{code: "measurement_missing", blocking: true}],
    outstanding: [{id: "out-1", kind: "WORK", title: "Hoàn thành QA", status: "OPEN", due_at: "2026-12-08T00:00:00Z", owner: "EMPLOYEE"}],
    excluded_sources: [{measurement_id: "m-ex", revision_id: "rev-ex", source_key: "EX-1", status: "SUBMITTED", suspended: true, retired: false, disposition: null}],
    progress: {
      goals: [{
        goal_id: "g1", name: "Doanh số", unit: "tỷ", method: "SUM", target: "10", weight: "100", actual: "8", direction: "HIGHER_IS_BETTER",
        sources: [{measurement_id: "m-1", revision_id: "r1", number: 1, source_key: "SO-01", occurred_at: "2026-11-20T00:00:00Z", source_kind: "EXTERNAL_REFERENCE", milestone: null, payload: {value: "8"}}],
      }],
    },
  };
  mocks.role = "MANAGER";
  mocks.row = {
    ...initial,
    status: "STALE",
    publication: {...publication, evidence: richEvidence},
    preview: {hash: "preview-2", known_at: "2026-12-05T00:00:00Z", result: score, evidence: richEvidence},
    cases: [{id: "case-1", version: 1, reason: "Bổ sung chứng từ", status: "REQUESTED", input_due_at: "2026-12-06T00:00:00Z", verification_due_at: "2026-12-07T00:00:00Z"}],
    actions: ["publish", "dispose", "request_case"],
  };
  const user = userEvent.setup();
  mount();
  await screen.findByText("Lan");
  await user.click(screen.getByRole("button", {name: "Căn cứ"}));

  expect(screen.getAllByText(/KPI chưa có đủ số đo xác minh/).length).toBeGreaterThan(0);
  expect(screen.getAllByText(/Việc còn mở tại lần công bố/).length).toBeGreaterThan(0);
  // Expand source detail to trigger progressApi.measurement query
  const sourceSummary = screen.getAllByText(/SO-01 · bản 1/)[0]!;
  await user.click(sourceSummary);
  expect((await screen.findAllByText("Bằng chứng đính kèm")).length).toBeGreaterThan(0);
  expect(screen.getAllByRole("link", {name: "Mở tài liệu bằng chứng"}).length).toBeGreaterThan(0);

  // Record disposition and request case
  await user.type(screen.getByLabelText("Nội dung quyết định hoặc đề nghị đối soát"), "Xử lý nguồn treo");
  await user.click(screen.getByRole("button", {name: "Ghi quyết định đối soát"}));
  await waitFor(() => expect(mocks.write).toHaveBeenCalledWith(
    "/api/v1/settlements/participants/participant/dispositions",
    expect.objectContaining({measurement_id: "m-ex", revision_id: "rev-ex"}),
  ));
});

it("lets HR acknowledge optional feedback before finalizing and decide cases", async () => {
  mocks.role = "HR";
  const pubWithOptional = {...publication, evidence: {...evidence, open_optional_count: 1}};
  mocks.row = {
    ...initial,
    status: "PUBLISHED",
    publication: pubWithOptional,
    cases: [{id: "case-1", version: 2, reason: "Xin mở cửa sổ", status: "REQUESTED", input_due_at: "2026-12-06T00:00:00Z", verification_due_at: "2026-12-07T00:00:00Z"}],
    discussions: [{id: "d1", publication_id: "publication", kind: "DISSENT", body: "Chưa đồng ý", author_id: "emp", reply_to_id: null, created_at: "2026-12-05T01:00:00Z", answered: false}],
    case_events: [{id: "ce1", case_id: "case-1", kind: "case_requested", body: "Đề nghị", created_at: "2026-12-05T02:00:00Z"}],
    history: [{id: "publication", number: 1, body: "Bản cũ", outcome: "SCORED", result: score, created_at: "2026-12-05T00:00:00Z"}],
    has_dissent: true,
    actions: ["finalize", "case_decision"],
  };
  const user = userEvent.setup();
  mount();
  await screen.findByText("Lan");

  const finalizeBtn = screen.getByRole("button", {name: "Kiểm tra để chốt hồ sơ"}) as HTMLButtonElement;
  await user.type(screen.getByLabelText("Ghi nhận kiểm tra quy trình và ý kiến còn khác"), "Đã kiểm tra quy trình");
  expect(finalizeBtn.disabled).toBe(true);
  await user.click(screen.getByRole("checkbox"));
  expect(finalizeBtn.disabled).toBe(false);
  await user.click(finalizeBtn);
  await user.click(screen.getByRole("button", {name: "Xác nhận chốt"}));
  await waitFor(() => expect(mocks.write).toHaveBeenCalledWith(
    "/api/v1/settlements/participants/participant/finalize",
    expect.objectContaining({acknowledge_open_optional_count: 1}),
  ));

  await user.click(screen.getByRole("button", {name: "Căn cứ"}));
  await user.type(screen.getByLabelText("Nội dung quyết định hoặc đề nghị đối soát"), "Chấp thuận");
  await user.click(screen.getByRole("button", {name: "Cho phép cửa sổ"}));
  await waitFor(() => expect(mocks.write).toHaveBeenCalledWith(
    "/api/v1/settlements/participants/participant/cases/case-1",
    expect.objectContaining({action: "approve", expected_case_version: 2}),
  ));

  await user.click(screen.getByRole("button", {name: "Giải trình & lịch sử"}));
  expect(screen.getByText(/Có ý kiến khác được ghi nhận/)).toBeTruthy();
  expect(screen.getByText(/Đối soát · Quản lý đề nghị/)).toBeTruthy();
});

it("lets MANAGER submit case requests, reply to questions, and view RATIO/MILESTONE sources", async () => {
  mocks.role = "MANAGER";
  const ratioAndMsEvidence = {
    ...evidence,
    progress: {
      goals: [
        {
          goal_id: "g-ratio", name: "Tỷ lệ đạt", unit: "%", method: "RATIO", target: "95", weight: "50", actual: "90", direction: "HIGHER_IS_BETTER",
          sources: [{measurement_id: "m-r", revision_id: "r-r", number: 1, source_key: "RAT-1", occurred_at: "2026-11-20T00:00:00Z", source_kind: "EXTERNAL_REFERENCE", milestone: null, payload: {numerator: "9", denominator: "10"}}],
        },
        {
          goal_id: "g-ms", name: "Mốc dự án", unit: "%", method: "MILESTONE", target: "100", weight: "50", actual: null, direction: "LOWER_IS_BETTER",
          sources: [{measurement_id: "m-m", revision_id: "r-m", number: 1, source_key: "MS-1", occurred_at: "2026-11-20T00:00:00Z", source_kind: "EXTERNAL_REFERENCE", milestone: 1, payload: {}}],
        },
      ],
    },
  };
  mocks.row = {
    ...initial,
    status: "PUBLISHED",
    publication: {...publication, evidence: ratioAndMsEvidence},
    preview: {hash: "p-hash", known_at: "2026-12-05T00:00:00Z", result: null, evidence: ratioAndMsEvidence},
    discussions: [{id: "q-1", publication_id: "publication", kind: "QUESTION", body: "Giải thích tỷ lệ?", author_id: "emp", reply_to_id: null, created_at: "2026-12-05T01:00:00Z", answered: false}],
    actions: ["request_case", "reply"],
  };
  const user = userEvent.setup();
  mount();
  await screen.findByText("Lan");

  await user.click(screen.getByRole("button", {name: "Căn cứ"}));
  expect(screen.getByText(/Tử \/ mẫu: 9 \/ 10/)).toBeTruthy();
  expect(screen.getByText("Mốc 2")).toBeTruthy();

  await user.click(screen.getByText("Đề nghị cửa sổ sửa số sau hạn"));
  await user.type(screen.getByLabelText("Nội dung quyết định hoặc đề nghị đối soát"), "Mở bổ sung");
  await user.click(screen.getByLabelText("RAT-1"));
  const inputDue = screen.getByLabelText("Hạn nhân viên nộp bổ sung") as HTMLInputElement;
  const verifyDue = screen.getByLabelText("Hạn quản lý xác minh") as HTMLInputElement;
  await user.type(inputDue, "2026-12-07T09:00");
  await user.type(verifyDue, "2026-12-08T09:00");
  await user.click(screen.getByRole("button", {name: "Gửi HR duyệt cửa sổ"}));
  await waitFor(() => expect(mocks.write).toHaveBeenCalledWith(
    "/api/v1/settlements/participants/participant/cases",
    expect.objectContaining({measurement_ids: ["m-r"], body: "Mở bổ sung"}),
  ));

  await user.click(screen.getByRole("button", {name: "Giải trình & lịch sử"}));
  await user.type(screen.getByLabelText("Nội dung giải trình hoặc phản hồi"), "Đã đối chiếu lại");
  await user.click(screen.getByRole("button", {name: "Gửi trả lời cho ý kiến này"}));
  await waitFor(() => expect(mocks.write).toHaveBeenCalledWith(
    "/api/v1/settlements/participants/participant/discuss",
    expect.objectContaining({kind: "REPLY", reply_to_id: "q-1"}),
  ));
});
