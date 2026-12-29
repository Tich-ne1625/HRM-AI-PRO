import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../../lib/api-client";
import { feedbackApi } from "../api";

vi.mock("../../../lib/api-client", () => ({ apiFetch: vi.fn() }));

const mockFetch = vi.mocked(apiFetch);

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue({});
});

describe("feedbackApi", () => {
  it("queries assignments, administration, context, options, coverage, and summary", async () => {
    await feedbackApi.list({ status: "OPEN", page: 1, q: "" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-assignments?status=OPEN&page=1");

    await feedbackApi.administration({ cycle_id: "c1" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-assignments?cycle_id=c1&view=administration");

    await feedbackApi.detail("a1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-assignments/a1");

    await feedbackApi.adminDetail("a1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-assignments/a1");

    await feedbackApi.context("p1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-context?participant_id=p1");

    await feedbackApi.options("p1", "PEER", { page: 2 });
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/v1/feedback-reviewer-options?page=2&participant_id=p1&relationship=PEER",
    );

    await feedbackApi.coverage("p1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-coverage?participant_id=p1");

    await feedbackApi.summary("e1", "c1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/e1/feedback?cycle_id=c1");
  });

  it("mutates single, batch, replace, cancel, and submit feedback endpoints", async () => {
    const batch = {
      participant_id: "p1",
      reviewer_ids: ["r1", "r2"],
      relationship: "PEER" as const,
      required: false,
      due_at: null,
      expected_evidence_version: 1,
    };
    await feedbackApi.createBatch(batch);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-assignments/bulk", {
      method: "POST",
      body: JSON.stringify(batch),
    });

    const single = {
      participant_id: "p1",
      reviewer_id: "r1",
      relationship: "SELF" as const,
      required: true,
      due_at: null,
      expected_evidence_version: 1,
    };
    await feedbackApi.create(single);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-assignments", {
      method: "POST",
      body: JSON.stringify(single),
    });

    await feedbackApi.update("a1", {
      expected_assignment_version: 1,
      expected_evidence_version: 2,
      required: true,
    });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-assignments/a1", {
      method: "PATCH",
      body: JSON.stringify({
        expected_assignment_version: 1,
        expected_evidence_version: 2,
        required: true,
      }),
    });

    await feedbackApi.cancel("a1", {
      expected_assignment_version: 1,
      expected_evidence_version: 2,
      reason_code: "WRONG_SELECTION",
    });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-assignments/a1", {
      method: "DELETE",
      body: JSON.stringify({
        expected_assignment_version: 1,
        expected_evidence_version: 2,
        reason_code: "WRONG_SELECTION",
      }),
    });

    await feedbackApi.replace("a1", {
      expected_assignment_version: 1,
      expected_evidence_version: 2,
      reviewer_id: "r3",
      due_at: null,
      reason_code: "REVIEWER_UNAVAILABLE",
    });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback-assignments/a1/replace", {
      method: "POST",
      body: JSON.stringify({
        expected_assignment_version: 1,
        expected_evidence_version: 2,
        reviewer_id: "r3",
        due_at: null,
        reason_code: "REVIEWER_UNAVAILABLE",
      }),
    });

    await feedbackApi.submit({
      assignment_id: "a1",
      rating: 4,
      comment: "Good",
      expected_assignment_version: 1,
      expected_evidence_version: 2,
    });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/feedback", {
      method: "POST",
      body: JSON.stringify({
        assignment_id: "a1",
        rating: 4,
        comment: "Good",
        expected_assignment_version: 1,
        expected_evidence_version: 2,
      }),
    });
  });
});
