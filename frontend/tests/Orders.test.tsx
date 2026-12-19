import { it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Assumptions, Orders, type OrderEvent } from "@/components/Orders";
import { defaults, compatible, fromBars } from "@/components/orderSettings";
import type { BarRecord } from "@/types/BarRecord";

it("shows only compatible execution intervals and separates slippage settings", () => {
  const set = vi.fn();
  render(<Assumptions value={defaults} interval="5m" set={set} />);
  expect(compatible("5m")).toEqual(["1m", "5m"]);
  fireEvent.change(screen.getByRole("combobox", { name: "entry slippage" }), {
    target: { value: "Ticks" },
  });
  expect(set).toHaveBeenCalledWith({
    ...defaults,
    entry: { unit: "Ticks", amount: "1" },
  });
  expect(
    screen.getByRole("combobox", { name: "Execution interval" }),
  ).toHaveValue("1m");
});

it("limits history to supplied Replay observations and filters equal-time events", () => {
  const order = {
    sequence: 1,
    at: "2026-01-05T10:00",
    order: "O1",
    position: "O1",
    strategy: "Morning",
    revision: 1,
    side: "Buy",
    purpose: "Entry",
    instrument: "ABC",
    kind: "L",
    validity: "DAY",
    status: "Requested",
    reason: "",
    quantity: 10,
    filled: 0,
    remaining: 10,
  } satisfies OrderEvent;
  const bars = [
    order,
    { ...order, sequence: 2, status: "Cancelled", reason: "Entry cutoff" },
  ].map((e) => ({
    decision_snapshot: { orders: [e] },
  })) as unknown as BarRecord[];
  const { rerender } = render(
    <Orders events={fromBars(bars.slice(0, 1))} activity="Replay" />,
  );
  expect(screen.queryByText(/Entry cutoff/)).toBeNull();
  rerender(<Orders events={fromBars(bars)} activity="Replay" />);
  fireEvent.change(screen.getByLabelText(/Filter by activity/), {
    target: { value: "Morning ABC Cancelled" },
  });
  expect(screen.getByText("1 matching events")).toBeTruthy();
  expect(screen.queryByText(/Requested/)).toBeNull();
  expect(screen.getByText(/Buy Entry · Cancelled/)).toBeTruthy();
});

it("shows missing earlier evidence without adding synthetic requests", () => {
  render(<Orders events={fromBars()} activity="Backtest" />);
  expect(
    screen.getByText(/Earlier results may lack order details/),
  ).toBeTruthy();
});
