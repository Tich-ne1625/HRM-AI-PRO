import { afterEach, expect, it, vi } from "vitest";
import { workApi } from "../../work-management/api";

afterEach(() => vi.unstubAllGlobals());

it.each([
  ["plans/plan/actions", "/api/v1/work-management/plans/plan/actions"],
  ["/api/v1/settlements/participants/person/publish", "/api/v1/settlements/participants/person/publish"],
  ["/api/v1/settlements/cycles/cycle/close", "/api/v1/settlements/cycles/cycle/close"],
])("sends a confirmed command to its actual domain endpoint: %s", async (path, expected) => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ok: true})));
  vi.stubGlobal("fetch", fetch);
  await workApi.write(path, {client_request_id: "receipt", expected_version: 3});
  expect(fetch.mock.calls[0]?.[0]).toBe(expected);
  expect(fetch.mock.calls[0]?.[1]).toMatchObject({method: "POST", credentials: "include"});
});
