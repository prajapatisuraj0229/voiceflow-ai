import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { formatDuration, humanizeLabel, maskPhoneNumber } from "@/lib/formatters";
import { StatusBadge, EmptyState, statusTone } from "@/components/ui/primitives";

describe("formatters", () => {
  it("masks phone numbers leaving only last 4 digits", () => {
    expect(maskPhoneNumber("+14155550101")).toBe("+*******0101");
    expect(maskPhoneNumber("1234")).toBe("****");
  });

  it("formats call duration cleanly", () => {
    expect(formatDuration(185)).toBe("3m 5s");
    expect(formatDuration(45)).toBe("45s");
    expect(formatDuration(null)).toBe("—");
  });

  it("humanizes snake_case labels", () => {
    expect(humanizeLabel("appointment_scheduled")).toBe("Appointment Scheduled");
  });
});

describe("UI primitives", () => {
  it("maps statuses to accessible tones", () => {
    expect(statusTone("qualified")).toBe("success");
    expect(statusTone("pending")).toBe("warning");
    expect(statusTone("failed")).toBe("error");
    expect(statusTone("simulated")).toBe("indigo");
  });

  it("renders StatusBadge and EmptyState", () => {
    render(<StatusBadge label="opted_out" />);
    expect(screen.getByText("opted out")).toBeInTheDocument();

    render(<EmptyState title="No leads" description="Create a lead to get started." />);
    expect(screen.getByText("No leads")).toBeInTheDocument();
  });
});
