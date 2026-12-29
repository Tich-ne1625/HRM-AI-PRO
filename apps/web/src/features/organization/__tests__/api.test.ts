import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../../lib/api-client";
import { organizationApi, referenceLabel } from "../api";
import { handoverApi } from "../handover-api";

vi.mock("../../../lib/api-client", () => ({ apiFetch: vi.fn() }));

const mockFetch = vi.mocked(apiFetch);

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue({});
});

describe("organizationApi & handoverApi", () => {
  it("formats referenceLabel fallback chain", () => {
    const base = { id: "1", code: "ENG", is_active: true, created_at: "", updated_at: "" };
    expect(referenceLabel({ ...base, name: "Kỹ thuật" })).toBe("Kỹ thuật");
    expect(referenceLabel({ ...base, title: "Trưởng nhóm" })).toBe("Trưởng nhóm");
    expect(referenceLabel(base)).toBe("ENG");
  });

  it("calls reference, employee, and linkable-user endpoints", async () => {
    await organizationApi.references("departments", { page: 1, is_active: true, q: "" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/departments?page=1&is_active=true");

    await organizationApi.saveReference("positions", null, { code: "DEV", title: "Dev" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/positions", {
      method: "POST",
      body: JSON.stringify({ code: "DEV", title: "Dev" }),
    });

    await organizationApi.saveReference("departments", "d1", { name: "Sales" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/departments/d1", {
      method: "PATCH",
      body: JSON.stringify({ name: "Sales" }),
    });

    await organizationApi.employees({ q: "An" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees?q=An");

    await organizationApi.employee("e1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/e1");

    await organizationApi.saveEmployee(null, { display_name: "An" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees", {
      method: "POST",
      body: JSON.stringify({ display_name: "An" }),
    });

    await organizationApi.saveEmployee("e1", { display_name: "An 2" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/e1", {
      method: "PATCH",
      body: JSON.stringify({ display_name: "An 2" }),
    });

    await organizationApi.lookup("a@b.com");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/linkable-users?email=a%40b.com");
  });

  it("calls manager handover endpoints", async () => {
    await handoverApi.options("e1", 2, "lan");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/e1/manager-handover-options?page=2&q=lan");

    const draft = { new_manager_id: "m2", expected_updated_at: "2026-12-01", reason: "Reorg" };
    await handoverApi.preview("e1", draft);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/e1/manager-handovers/preview", {
      method: "POST",
      body: JSON.stringify(draft),
    });

    await handoverApi.confirm("e1", { ...draft, preview_hash: "h1", client_request_id: "req1" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/e1/manager-handovers", {
      method: "POST",
      body: JSON.stringify({ ...draft, preview_hash: "h1", client_request_id: "req1" }),
    });

    await handoverApi.history("e1", 1);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/e1/manager-handovers?page=1");

    await handoverApi.receipt("r1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/manager-handovers/r1");
  });
});
