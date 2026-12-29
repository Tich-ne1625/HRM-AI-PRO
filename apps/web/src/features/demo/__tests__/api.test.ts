// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { demoApi } from "../api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("demoApi", () => {
  it("fetches demo status from /api/v1/demo/status", async () => {
    const payload = {
      demo_mode: true,
      ai_mode: "demo_mock" as const,
      accounts: [
        {
          email: "hr.demo@example.com",
          role: "HR" as const,
          display_name: "Minh Anh",
          summary: "Quản trị chu kỳ",
        },
      ],
    };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(payload), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(demoApi.status()).resolves.toEqual(payload);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/demo/status",
      expect.objectContaining({ credentials: "include", cache: "no-store" }),
    );
  });

  it("posts account switch email to /api/v1/demo/switch", async () => {
    const nextUser = {
      id: "user-2",
      email: "binh.demo@example.com",
      role: "EMPLOYEE" as const,
      is_active: true,
      employee_id: "emp-2",
    };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(nextUser), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(demoApi.switchAccount("binh.demo@example.com")).resolves.toEqual(nextUser);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/demo/switch",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ email: "binh.demo@example.com" }),
      }),
    );
  });

  it.each(["VERIFICATION_DUE", "RESPONSE_DUE", "RESET_SCHEDULE"] as const)(
    "advances demo cycle timeline with stage %s",
    async (stage) => {
      const responseBody = { cycle_id: "cycle-1", stage };
      const fetchMock = vi.fn().mockResolvedValue(
        new Response(JSON.stringify(responseBody), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      );
      vi.stubGlobal("fetch", fetchMock);

      await expect(demoApi.advanceCycle("cycle-1", stage)).resolves.toEqual(responseBody);
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/demo/advance-cycle/cycle-1",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({ stage }),
        }),
      );
    },
  );

  it("resets demo dataset via POST /api/v1/demo/reset", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "reset" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(demoApi.reset()).resolves.toEqual({ status: "reset" });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/demo/reset",
      expect.objectContaining({ method: "POST" }),
    );
  });
});
