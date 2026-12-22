import { afterEach, describe, expect, test } from "bun:test";

import { cleanup, fireEvent, render, screen } from "@testing-library/react";

import type { ChartOut } from "@/api/generated/types.gen";

import { SeatingChart } from "./seating-chart";

const chart: ChartOut = {
  event: "Test Concert",
  total_seats: 4,
  reserved_seats: 1,
  sections: [
    {
      id: "a",
      name: "Hall A",
      rows: [
        {
          id: "1",
          blocks: [
            {
              kind: "seats",
              seats: [
                { id: "a:1:1", number: 1, status: "free" },
                { id: "a:1:2", number: 2, status: "reserved" },
              ],
            },
            { kind: "aisle", seats: [] },
            {
              kind: "seats",
              seats: [
                { id: "a:1:3", number: 3, status: "free" },
                { id: "a:1:4", number: 4, status: "free" },
              ],
            },
          ],
        },
      ],
    },
  ],
};

afterEach(() => {
  cleanup();
});

describe("the seating chart", () => {
  test("renders every seat inside ONE shared viewport, with sticky row labels", () => {
    render(<SeatingChart chart={chart} />);

    const viewport = screen.getByTestId("chart-viewport");
    for (const seatId of ["a:1:1", "a:1:2", "a:1:3", "a:1:4"]) {
      const seat = screen.getByRole("button", { name: new RegExp(seatId) });
      expect(viewport.contains(seat)).toBe(true);
    }
    // One viewport for the whole map — no per-row scroll containers.
    expect(viewport.querySelectorAll(".overflow-auto").length).toBe(0);
    // The row label (a span, unlike the seat buttons) stays pinned while panning.
    const rowLabel = screen.getAllByText("1").find((el) => el.tagName === "SPAN");
    expect(rowLabel).toBeDefined();
    expect(rowLabel?.className).toContain("sticky");
  });

  test("reserved seats are disabled, free seats toggle when selectable", () => {
    const picked: string[] = [];
    render(<SeatingChart chart={chart} onToggleSeat={(id) => picked.push(id)} />);

    const reserved = screen.getByRole("button", { name: "Seat a:1:2 reserved" });
    expect((reserved as HTMLButtonElement).disabled).toBe(true);

    const free = screen.getByRole("button", { name: "Seat a:1:1 free" });
    expect((free as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(free);
    expect(picked).toEqual(["a:1:1"]);
  });

  test("without a selection handler, seats are not interactive", () => {
    render(<SeatingChart chart={chart} />);
    expect(
      (screen.getByRole("button", { name: "Seat a:1:1 free" }) as HTMLButtonElement).disabled
    ).toBe(true);
  });

  test("zoom in and out scale the whole map, reset restores 100%", () => {
    render(<SeatingChart chart={chart} />);

    const seat = screen.getByRole("button", { name: "Seat a:1:1 free" });
    expect(seat.style.width).toBe("32px");

    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(seat.style.width).toBe("40px"); // 125%

    fireEvent.click(screen.getByRole("button", { name: "Zoom out" }));
    fireEvent.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(seat.style.width).toBe("24px"); // 75%

    fireEvent.click(screen.getByRole("button", { name: "Reset zoom" }));
    expect(seat.style.width).toBe("32px");
  });

  test("zoom out stops at the smallest step", () => {
    render(<SeatingChart chart={chart} />);

    const zoomOut = screen.getByRole("button", { name: "Zoom out" });
    fireEvent.click(zoomOut);
    fireEvent.click(zoomOut);
    expect((zoomOut as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByRole("button", { name: "Seat a:1:1 free" }).style.width).toBe("16px");
  });
});
