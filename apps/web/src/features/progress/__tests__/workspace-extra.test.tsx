// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClientError } from "../../../lib/api-client";
import type { Checkin, Measurement, Metric, Metrics, Snapshot } from "../api";
import { CheckinDetail } from "../checkins";
import { Decision, ErrorMessage, History, Tabs } from "../shared";
import { HRProgress, MeasurementEditor, ProgressWorkspace } from "../workspace";

const mocks = vi.hoisted(() => ({
  role: "EMPLOYEE",
  query: "",
  replace: vi.fn(),
  metrics: vi.fn(),
  measurements: vi.fn(),
  measurement: vi.fn(),
  checkins: vi.fn(),
  checkin: vi.fn(),
  snapshots: vi.fn(),
  snapshot: vi.fn(),
  coordination: vi.fn(),
  write: vi.fn(),
  participants: vi.fn(),
  items: vi.fn(),
  item: vi.fn(),
  plan: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "owner", role: mocks.role } }),
}));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(mocks.query),
  useRouter: () => ({ replace: mocks.replace }),
}));

vi.mock("../api", () => ({ progressApi: mocks }));
vi.mock("../../work-management/api", () => ({ workApi: mocks }));

const page = <T,>(items: T[]) => ({ items, total: items.length, page: 1, page_size: 20 });

const sumGoal: Metric = {
  goal_id: "goal",
  name: "Hồ sơ đã kiểm tra",
  method: "SUM",
  unit: "hồ sơ",
  target: "100",
  actual: "25",
  data_status: "VERIFIED",
  source_count: 1,
  pending_count: 0,
  specification: {
    id: "goal",
    definition_id: "def-1",
    baseline: "0",
    target: "100",
    weight: "50",
    method: "SUM",
    source: "Mỗi hồ sơ riêng biệt",
    acceptance: "QA xác nhận",
    numerator: null,
    denominator: null,
    milestones: [],
    definition: { code: "CASE", name: "Hồ sơ", direction: "HIGHER_IS_BETTER", unit: "hồ sơ" },
  },
};

const milestoneGoal: Metric = {
  goal_id: "goal-ms",
  name: "Ra mắt hệ thống",
  method: "MILESTONE",
  unit: "%",
  target: "100",
  actual: null,
  data_status: "RULE_INCOMPATIBLE",
  source_count: 0,
  pending_count: 0,
  specification: {
    id: "goal-ms",
    definition_id: "def-2",
    baseline: "0",
    target: "100",
    weight: "50",
    method: "MILESTONE",
    source: "Biên bản nghiệm thu",
    acceptance: "PM ký",
    numerator: null,
    denominator: null,
    milestones: [
      { title: "Bản alpha", weight: "40" },
      { title: "Go-live", weight: "60" },
    ],
    definition: { code: "REL", name: "Release", direction: "HIGHER_IS_BETTER", unit: "%" },
  },
};

const baseMetrics: Metrics = {
  plan_id: "plan",
  plan_version: 5,
  measurement_version: 2,
  employee_name: "Huy",
  owner_id: "owner",
  manager_id: "owner",
  can_submit: true,
  can_schedule: true,
  start_date: "2026-10-01",
  end_date: "2026-12-31",
  goals: [sumGoal, milestoneGoal],
};

const baseMeasurement: Measurement = {
  id: "m-1",
  plan_id: "plan",
  goal_id: "goal",
  version: 2,
  number: 2,
  source_key: "CASE-001",
  source_kind: "EXTERNAL_REFERENCE",
  work_item_id: null,
  occurred_at: "2026-11-25T08:00:00Z",
  milestone: null,
  status: "RETURNED",
  suspended: true,
  input_closed: true,
  next_actor: "Nhân viên",
  kind: "VOID",
  payload: { value: null, body: "Rút số đo trùng", url: "https://example.com/ev" },
  method: "SUM",
  actions: ["draft", "submit"],
  effective: { number: 1, kind: "VALUE", payload: { value: "10" } },
  is_correction: true,
  revisions: [
    { id: "r1", number: 1, kind: "VALUE", payload: { body: "Bản đầu" }, created_at: "2026-11-20T08:00:00Z" },
  ],
  history: page([
    { id: "ev1", kind: "measurement.draft", body: "Lưu bản khai", created_at: "2026-11-25T08:00:00Z", actor_id: "owner" },
  ]),
};

function mount(content: ReactNode) {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(<QueryClientProvider client={cache}>{content}</QueryClientProvider>);
  return cache;
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "EMPLOYEE";
  mocks.query = "";
  mocks.participants.mockResolvedValue(
    page([{ plan_id: "plan", participant_id: "p1", employee_name: "Huy", cycle_name: "Q4" }]),
  );
  mocks.metrics.mockResolvedValue(baseMetrics);
  mocks.measurements.mockResolvedValue(page([baseMeasurement]));
  mocks.measurement.mockResolvedValue(baseMeasurement);
  mocks.checkins.mockResolvedValue(page([]));
  mocks.snapshots.mockResolvedValue(page([{ id: "snap-1", version: 3, created_at: "2026-11-28T08:00:00Z" }]));
  mocks.snapshot.mockResolvedValue({
    id: "snap-1",
    version: 3,
    known_at: "2026-11-28T08:00:00Z",
    content_hash: "h",
    goals: [sumGoal, milestoneGoal],
    sources: page([
      {
        measurement_id: "m-1",
        number: 1,
        source_key: "CASE-001",
        occurred_at: "2026-11-25T08:00:00Z",
        payload: { value: "10" },
      },
    ]),
  } satisfies Snapshot);
  mocks.write.mockResolvedValue({ ...baseMeasurement, version: 3 });
  mocks.items.mockResolvedValue(
    page([
      {
        id: "w-1",
        plan_id: "plan",
        goal_id: "goal",
        title: "Kiểm thử API",
        source_key: "WORK-1",
      },
    ]),
  );
  mocks.plan.mockResolvedValue({
    id: "plan",
    start_date: "2026-10-01",
    end_date: "2026-12-31",
  });
});

describe("ProgressWorkspace extended coverage", () => {
  it("filters by date window, opens source list, measurement detail, and snapshot history", async () => {
    const user = userEvent.setup();
    mount(<ProgressWorkspace mode="measurements" />);

    expect(await screen.findByText("Cần kiểm tra cách đo đã duyệt")).toBeTruthy();

    // Date window filter & reset
    await user.click(screen.getByText("Xem tiến trình theo khoảng ngày"));
    fireEvent.change(screen.getByLabelText("Từ ngày"), { target: { value: "2026-10-05" } });
    fireEvent.change(screen.getByLabelText("Đến ngày"), { target: { value: "2026-11-30" } });
    await user.click(screen.getByRole("button", { name: "Xem theo khoảng" }));
    await waitFor(() =>
      expect(mocks.metrics).toHaveBeenCalledWith("plan", "2026-10-05", "2026-11-30"),
    );
    await user.click(screen.getByRole("button", { name: "Xem cả kỳ" }));
    await waitFor(() => expect(mocks.metrics).toHaveBeenCalledWith("plan", undefined, undefined));

    // Open SourceList for first goal and navigate to MeasurementDetail
    const sourceBtns = screen.getAllByRole("button", { name: "Xem các nguồn số đo" });
    await user.click(sourceBtns[0]!);
    expect(await screen.findByText("CASE-001")).toBeTruthy();
    expect(screen.getByText(/Đề nghị rút cả dòng nguồn/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Xem số đo" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/Nguồn đang bị treo/)).toBeTruthy();
    expect(within(dialog).getByText(/Đã qua hạn nộp/)).toBeTruthy();
    expect(within(dialog).getByText(/Người giữ bước: Nhân viên/)).toBeTruthy();

    await user.click(within(dialog).getByRole("tab", { name: "Bằng chứng" }));
    expect(within(dialog).getByRole("link", { name: "Mở nguồn tham chiếu bên ngoài" })).toBeTruthy();
    await user.click(within(dialog).getByRole("tab", { name: "Lịch sử" }));
    expect(within(dialog).getAllByText("Lưu bản khai").length).toBeGreaterThan(0);
    await user.click(within(dialog).getByRole("button", { name: "Đóng Chi tiết số đo KPI" }));

    // Open SnapshotList -> SnapshotDetail -> Historical revision
    mocks.measurement.mockResolvedValue({
      ...baseMeasurement,
      selected_revision: {
        number: 1,
        kind: "VALUE",
        payload: { value: "10", body: "Chứng từ bản 1", url: "https://example.com/v1" },
        created_at: "2026-11-20T08:00:00Z",
      },
    });
    await user.click(screen.getByRole("button", { name: "Lịch sử số liệu" }));
    await user.click(await screen.findByRole("button", { name: "Xem số liệu và nguồn tại mốc này" }));
    await user.click(
      await screen.findByRole("button", { name: "Xem bản số đo và bằng chứng tại mốc này" }),
    );
    expect(await screen.findByText("Bản nguồn đang đối chiếu: 1")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Bằng chứng của đúng bản này" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Mở bản hiện hành để xử lý" }));
    expect(mocks.measurement).toHaveBeenCalled();
  });

  it("lets manager schedule checkins, shows checkin alerts, and saves preparation & followups", async () => {
    mocks.role = "MANAGER";
    const checkinItem: Checkin = {
      id: "chk-1",
      plan_id: "plan",
      version: 2,
      title: "Rà soát tháng 11",
      status: "PUBLISHED",
      scheduled_at: "2026-11-25T08:00:00Z",
      verification_due_at: "2026-12-31T08:00:00Z",
      period_start: "2026-11-01",
      period_end: "2026-11-25",
      owner_id: "emp-1",
      manager_id: "owner",
      publication: 2,
      acknowledged_publication: 1,
      clarification_pending: true,
      snapshot_id: "snap-1",
      overdue: true,
      can_prepare: true,
      actions_open: true,
      actions: ["publish", "reschedule", "create_followup"],
      preparations: [{ author_id: "owner", body: "Cũ", shared: true, version: 1 }],
      publications: [
        {
          number: 1,
          body: "Biên bản kỳ 1",
          created_at: "2026-11-25T08:00:00Z",
          preparations: [{ author_id: "emp-1", body: "Chuẩn bị NV" }],
        },
      ],
      snapshot: { id: "snap-1", version: 3, known_at: "2026-11-28T08:00:00Z", goals: [sumGoal] },
      followups: page([
        {
          id: "f-1",
          version: 1,
          body: "Hành động đã hủy",
          owner_id: "owner",
          reviewer_id: "emp-1",
          due_at: "2026-12-01T08:00:00Z",
          status: "CANCELLED",
          actions: [],
          overdue: true,
        },
      ]),
      history: page([]),
    };
    mocks.checkins.mockResolvedValue(page([checkinItem]));
    mocks.checkin.mockResolvedValue(checkinItem);
    mocks.write.mockResolvedValue(checkinItem);

    const user = userEvent.setup();
    mount(<ProgressWorkspace mode="checkins" />);

    expect(await screen.findByText(/Đã qua lịch hẹn/)).toBeTruthy();
    expect(screen.getByText("Cần quản lý phản hồi câu hỏi")).toBeTruthy();
    expect(screen.getByText("Nhân viên chưa xác nhận đã đọc bản mới nhất")).toBeTruthy();

    // Schedule new check-in
    await user.click(screen.getByRole("button", { name: "Lên lịch check-in" }));
    await user.click(screen.getByRole("button", { name: "Gợi ý sau 7 ngày" }));
    await user.click(screen.getByRole("button", { name: "Gợi ý sau 14 ngày" }));
    await user.click(screen.getByRole("button", { name: "Xem lại lịch hẹn" }));
    await user.click(screen.getByRole("button", { name: "Tạo lịch và thông báo" }));
    await waitFor(() =>
      expect(mocks.write).toHaveBeenCalledWith(
        "progress/plans/plan/checkins",
        expect.objectContaining({ expected_version: 5, title: "Rà soát tiến trình và hỗ trợ" }),
      ),
    );
  });

  it("renders CheckinDetail preparation, publications, snapshot, and cancelled followup", async () => {
    mocks.role = "MANAGER";
    const checkinItem: Checkin = {
      id: "chk-1",
      plan_id: "plan",
      version: 2,
      title: "Rà soát tháng 11",
      status: "OPEN",
      scheduled_at: "2026-11-25T08:00:00Z",
      verification_due_at: "2026-12-31T08:00:00Z",
      period_start: "2026-11-01",
      period_end: "2026-11-25",
      owner_id: "emp-1",
      manager_id: "owner",
      publication: 1,
      acknowledged_publication: null,
      clarification_pending: true,
      snapshot_id: "snap-1",
      overdue: false,
      can_prepare: true,
      actions_open: true,
      actions: ["reschedule", "publish", "create_followup"],
      preparations: [{ author_id: "owner", body: "Sẵn sàng", shared: true, version: 1 }],
      publications: [
        {
          number: 1,
          body: "Biên bản gốc",
          created_at: "2026-11-25T08:00:00Z",
          preparations: [{ author_id: "emp-1", body: "Ghi chú" }],
        },
      ],
      snapshot: { id: "snap-1", version: 3, known_at: "2026-11-28T08:00:00Z", goals: [sumGoal] },
      followups: page([
        {
          id: "f-1",
          version: 1,
          body: "Hành động trễ",
          owner_id: "owner",
          reviewer_id: "emp-1",
          due_at: "2026-12-01T08:00:00Z",
          status: "CANCELLED",
          actions: [],
          overdue: true,
        },
      ]),
      history: page([]),
    };
    mocks.checkin.mockResolvedValue(checkinItem);
    mocks.write.mockResolvedValue(checkinItem);
    const user = userEvent.setup();
    mount(<CheckinDetail id="chk-1" close={vi.fn()} />);

    await screen.findByLabelText("Nội dung chuẩn bị");
    await user.click(screen.getByRole("button", { name: "Xem lại phần chuẩn bị" }));
    await user.click(screen.getByRole("button", { name: "Xác nhận lưu phần chuẩn bị" }));
    await waitFor(() =>
      expect(mocks.write).toHaveBeenCalledWith(
        "checkins/chk-1/preparation",
        expect.objectContaining({ expected_version: 1, shared: true }),
      ),
    );

    await user.click(screen.getByRole("tab", { name: "Biên bản" }));
    expect(screen.getAllByText(/Biên bản gốc/).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Đối chiếu nguồn tại mốc này" })).toBeTruthy();

    await user.click(screen.getByRole("tab", { name: "Hành động" }));
    expect(screen.getByText(/Đã quá hạn/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Giao hành động hỗ trợ" }));
    expect(screen.getByLabelText("Thay thế hành động đã hủy (nếu có)")).toBeTruthy();
  });

  it("supports MeasurementEditor WORK source, MILESTONE, and VOID edit mode", async () => {
    mocks.items.mockResolvedValue(
      page([
        {
          id: "w-1",
          plan_id: "plan",
          goal_id: "goal-ms",
          title: "Kiểm thử API",
          source_key: "WORK-1",
        },
      ]),
    );
    const user = userEvent.setup();
    mount(<MeasurementEditor metrics={baseMetrics} goal={milestoneGoal} dirty={vi.fn()} saved={vi.fn()} />);

    await user.selectOptions(screen.getByLabelText("Nguồn số liệu"), "WORK");
    await waitFor(() => expect(mocks.items).toHaveBeenCalled());
    await user.selectOptions(screen.getByLabelText("Chọn công việc thuộc KPI này"), "w-1");
    await user.selectOptions(screen.getByLabelText("Mốc theo kế hoạch đã duyệt"), "0");
    fireEvent.change(screen.getByLabelText("Mô tả bằng chứng và cách đối chiếu"), {
      target: { value: "Hoàn thành alpha" },
    });
    await user.click(screen.getByRole("button", { name: "Xem lại số đo" }));
    await user.click(screen.getByRole("button", { name: "Lưu bản khai" }));
    await waitFor(() =>
      expect(mocks.write).toHaveBeenCalledWith(
        "progress/goals/goal-ms/measurements",
        expect.objectContaining({ source_kind: "WORK", work_item_id: "w-1", milestone: 0 }),
      ),
    );

    // Edit mode with stale warning + VOID
    mocks.measurement.mockResolvedValue({ ...baseMeasurement, version: 9 });
    mount(
      <MeasurementEditor
        metrics={baseMetrics}
        goal={sumGoal}
        existing={baseMeasurement}
        dirty={vi.fn()}
        saved={vi.fn()}
      />,
    );
    await screen.findByText(/Số đo vừa được cập nhật/);
    await user.click(screen.getByRole("button", { name: "Đã xem trạng thái mới" }));
    await user.selectOptions(screen.getByLabelText("Loại đề nghị"), "VOID");
    await user.click(screen.getAllByRole("button", { name: "Xem lại số đo" })[1]!);
    expect(screen.getByText(/Đề nghị rút nguồn/)).toBeTruthy();
  });

  it("renders HRProgress coordination modal and shared ErrorMessage/Tabs/History/Decision", async () => {
    mocks.coordination.mockResolvedValue({
      employee_name: "Huy",
      measurements: { VERIFIED: 2 },
      checkins: {},
      actions: { DONE: 1 },
      overdue: { checkins: 1, actions: 0, measurements: 2 },
      needs_hr: true,
    });
    mount(<HRProgress plan="plan" close={vi.fn()} />);
    expect(await screen.findByText(/Cần kiểm tra tài khoản hoặc quan hệ quản lý/)).toBeTruthy();
    expect(screen.getByText("Đã xác minh: 2")).toBeTruthy();
    expect(screen.getByText("Chưa phát sinh")).toBeTruthy();

    // Shared helpers: ErrorMessage, Tabs keyboard nav, History labels, Decision reschedule
    const change = vi.fn();
    const user = userEvent.setup();
    mount(
      <div>
        <ErrorMessage error={new ApiClientError(409, "stale_version", "stale")} />
        <ErrorMessage error={new ApiClientError(400, "unknown_xyz", "bad")} />
        <ErrorMessage error={new Error("net")} />
        <Tabs names={["Một", "Hai", "Ba"]} active={0} change={change} />
        <History
          items={[
            { id: "1", kind: "checkin.create", body: "Created", created_at: "2026-11-20T08:00:00Z", actor_id: "u1" },
            { id: "2", kind: "other.xyz", body: "", created_at: "2026-11-20T08:00:00Z", actor_id: "u1" },
          ]}
        />
        <Decision path="checkins/c1/actions" version={1} actions={["reschedule"]} dirty={vi.fn()} />
      </div>,
    );

    expect(screen.getByText(/Dữ liệu đã thay đổi/)).toBeTruthy();
    expect(screen.getByText(/Bước xử lý đã thay đổi/)).toBeTruthy();
    expect(screen.getByText(/Chưa kết nối được/)).toBeTruthy();
    expect(screen.getByText("Tạo mới")).toBeTruthy();
    expect(screen.getByText("Cập nhật tiến trình")).toBeTruthy();

    const firstTab = screen.getByRole("tab", { name: "Một" });
    firstTab.focus();
    fireEvent.keyDown(screen.getByRole("tablist"), { key: "ArrowRight" });
    expect(change).toHaveBeenCalledWith(1);
    fireEvent.keyDown(screen.getByRole("tablist"), { key: "End" });
    expect(change).toHaveBeenCalledWith(2);
    fireEvent.keyDown(screen.getByRole("tablist"), { key: "Home" });
    expect(change).toHaveBeenCalledWith(0);
    fireEvent.keyDown(screen.getByRole("tablist"), { key: "ArrowLeft" });
    expect(change).toHaveBeenCalledWith(2);

    expect(screen.getByLabelText("Lịch hẹn mới")).toBeTruthy();
    await user.type(screen.getByLabelText("Nhận xét / nội dung quyết định"), "Đổi lịch");
    fireEvent.change(screen.getByLabelText("Lịch hẹn mới"), { target: { value: "2026-12-10T09:00" } });
    await user.click(screen.getByRole("button", { name: "Xem lại trước khi gửi" }));
    await user.click(screen.getByRole("button", { name: "Xác nhận gửi" }));
    await waitFor(() =>
      expect(mocks.write).toHaveBeenCalledWith(
        "checkins/c1/actions",
        expect.objectContaining({ action: "reschedule" }),
      ),
    );
  });
});
