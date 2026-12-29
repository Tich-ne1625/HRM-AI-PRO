// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SystemStatus } from "../system-status";

describe("SystemStatus", () => {
  it("renders connected state when API is available", () => {
    render(<SystemStatus status={{ kind: "available", service: "api" }} />);
    expect(screen.getByText("API connected")).toBeTruthy();
    expect(screen.getByText(/FastAPI process is responding/)).toBeTruthy();
  });

  it("renders unavailable state when API is offline", () => {
    render(<SystemStatus status={{ kind: "unavailable" }} />);
    expect(screen.getByText("API unavailable")).toBeTruthy();
    expect(screen.getByText(/API is offline/)).toBeTruthy();
  });
});
