// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { ApiClientError } from "../../../lib/api-client";
import { detailLocation } from "../../workspace/detail-context";
import { workspaceRouteAllowed } from "../../workspace/navigation-model";
import { ManagerHandoverPanel } from "../manager-handover";
import type { Employee } from "../api";

const mocks = vi.hoisted(() => ({options: vi.fn(), history: vi.fn(), preview: vi.fn(), confirm: vi.fn()}));
vi.mock("../handover-api", () => ({handoverApi: mocks}));
const employee: Employee = {id: "alice", employee_code: "EMP-1", display_name: "Nhân viên", department_id: "dept", department_name: "CSKH", position_id: "pos", position_title: "Chuyên viên", manager_id: "old", manager_name: "Quản lý cũ", user_id: "account", employment_status: "ACTIVE", created_at: "2026-12-09T00:00:00Z", updated_at: "2026-12-09T01:00:00Z"};
const impact = {employee_id: "alice", employee_name: "Nhân viên", old_manager: "Quản lý cũ", new_manager: "Quản lý mới", reason: "Điều phối nhân sự", counts: {plans: 1, work: 3, goal_requests: 1}, cycles: [], blockers: [], preview_hash: "a".repeat(64)};
function mount(canEdit = true) {
  const cache = new QueryClient({defaultOptions: {queries: {retry: false}, mutations: {retry: false}}});
  render(<QueryClientProvider client={cache}><ManagerHandoverPanel employee={employee} canEdit={canEdit} /></QueryClientProvider>);
}
async function draft() {
  await screen.findByRole("option", {name: "Quản lý mới · M2"});
  fireEvent.change(screen.getByLabelText("Quản lý mới"), {target: {value: "new"}});
  fireEvent.change(screen.getByLabelText("Lý do bàn giao"), {target: {value: "Điều phối nhân sự"}});
}
beforeEach(() => {
  vi.resetAllMocks();
  mocks.options.mockResolvedValue({items: [{id: "new", display_name: "Quản lý mới", employee_code: "M2"}], total: 1, page: 1});
  mocks.history.mockResolvedValue({items: [], total: 0, page: 1});
  mocks.preview.mockResolvedValue(impact);
  mocks.confirm.mockResolvedValue({...impact, id: "receipt", effective_at: "2026-12-09T02:00:00Z"});
});

it("requires preview and a separate explicit HR confirmation", async () => {
  mount(); await draft(); const user = userEvent.setup();
  await user.click(screen.getByRole("button", {name: "Xem trước bàn giao"}));
  await screen.findByRole("button", {name: "Xác nhận bàn giao ngay"});
  expect(mocks.confirm).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", {name: "Xác nhận bàn giao ngay"}));
  await waitFor(() => expect(mocks.confirm).toHaveBeenCalledWith("alice", expect.objectContaining({new_manager_id: "new", reason: "Điều phối nhân sự", expected_updated_at: employee.updated_at, preview_hash: impact.preview_hash, client_request_id: expect.any(String)})));
  expect(await screen.findByRole("link", {name: "Xem biên nhận"})).toBeTruthy();
  expect(detailLocation("/manager-handovers/receipt")?.kind).toBe("handover");
});

it("retains the draft and request UUID after a lost response", async () => {
  mocks.confirm.mockRejectedValue(new ApiClientError(503, "unavailable", "Try again"));
  mount(); await draft(); const user = userEvent.setup();
  await user.click(screen.getByRole("button", {name: "Xem trước bàn giao"}));
  await user.click(await screen.findByRole("button", {name: "Xác nhận bàn giao ngay"}));
  await screen.findByRole("alert");
  expect((screen.getByLabelText("Lý do bàn giao") as HTMLTextAreaElement).value).toBe("Điều phối nhân sự");
  await user.click(screen.getByRole("button", {name: "Xác nhận bàn giao ngay"}));
  await waitFor(() => expect(mocks.confirm).toHaveBeenCalledTimes(2));
  expect(mocks.confirm.mock.calls[0]![1].client_request_id).toBe(mocks.confirm.mock.calls[1]![1].client_request_id);
});

it("shows blockers and prevents confirmation without changing versions automatically", async () => {
  mocks.preview.mockResolvedValue({...impact, blockers: [{code: "feedback_deadline_passed", cycle: "Tháng 12"}]});
  mount(); await draft(); const user = userEvent.setup();
  await user.click(screen.getByRole("button", {name: "Xem trước bàn giao"}));
  expect((await screen.findByRole("button", {name: "Xác nhận bàn giao ngay"}) as HTMLButtonElement).disabled).toBe(true);
  expect(screen.getByRole("alert").textContent).toContain("không tự nới hạn");
  expect(mocks.confirm).not.toHaveBeenCalled();
});

it("keeps receiving-manager history read-only and ADMIN outside this workflow", async () => {
  mount(false); await screen.findByText("Lịch sử bàn giao quản lý");
  expect(mocks.options).not.toHaveBeenCalled();
  expect(screen.queryByRole("button", {name: "Xem trước bàn giao"})).toBeNull();
  expect(workspaceRouteAllowed("ADMIN", "/manager-handovers/receipt")).toBe(false);
});
