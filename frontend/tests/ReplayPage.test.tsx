import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { IChartApi } from "lightweight-charts";
import { ReplayPage } from "@/pages/ReplayPage";
import { buildTradeMarkers } from "@/chart/markers/tradeMarkers";
import { renderTradeZones } from "@/chart/overlays/tradeZones";
import { buildFastSMAData } from "@/chart/indicators/sma";
import type { BarRecord, ConfirmedExecution } from "@/types/BarRecord";

vi.mock("@/components/CandleChart", () => ({
  CandleChart: ({ records }: { records: BarRecord[] }) => (
    <div data-testid="visible">{records.map((r) => r.close).join(",")}</div>
  ),
}));

const timestamp = (index: number) =>
  `2026-01-05T09:${15 + index * 15}:00+05:30`;
const buy: ConfirmedExecution = {
  event: "BUY",
  timestamp: timestamp(1),
  symbol: "RELIANCE",
  quantity: 20,
  price: 100,
  reference_price: 100,
  charges: { brokerage: 0.6, taxes: 1, total_cost: 1.6 },
  net_pnl: null,
};
const stop: ConfirmedExecution = {
  ...buy,
  event: "STOP_EXIT",
  price: 98,
  reference_price: 98,
  charges: { brokerage: 0.59, taxes: 0.98, total_cost: 1.57 },
  net_pnl: -43.17,
};

function bar(index: number): BarRecord {
  const closed = index > 0;
  const open = index === 2;
  return {
    timestamp: timestamp(index),
    open: 100,
    high: 111,
    low: index === 1 ? 97 : 99,
    close: open ? 110 : 100,
    volume: 1000,
    strategy: "test",
    state: null,
    signal: "BUY",
    decision_snapshot: { fast_sma: index === 2 ? 110 : 100 },
    executions:
      index === 1
        ? [buy, stop]
        : open
          ? [
              {
                ...buy,
                timestamp: timestamp(2),
                quantity: 19,
                charges: { brokerage: 0.57, taxes: 0.95, total_cost: 1.52 },
              },
            ]
          : [],
    position_size: open ? 19 : 0,
    cash: open ? 8055.31 : closed ? 9956.83 : 10000,
    equity: open ? 10145.31 : closed ? 9956.83 : 10000,
    drawdown: 0,
    financials: {
      initial_capital: 10000,
      position_value: open ? 2090 : 0,
      gross_realized_pnl: closed ? -40 : 0,
      net_realized_pnl: closed ? -43.17 : 0,
      gross_unrealized_pnl: open ? 190 : 0,
      unrealized_pnl: open ? 188.48 : 0,
      open_position_charges: open ? 1.52 : 0,
      total_incurred_charges: open ? 4.69 : closed ? 3.17 : 0,
      account_pnl: open ? 145.31 : closed ? -43.17 : 0,
      account_return_pct: open ? 1.4531 : closed ? -0.4317 : 0,
      completed_trade_count: closed ? 1 : 0,
      net_profitable_trade_count: 0,
      net_losing_trade_count: closed ? 1 : 0,
      net_breakeven_trade_count: 0,
      net_profitable_trade_rate_pct: closed ? 0 : null,
      mean_net_pnl_per_completed_trade: closed ? -43.17 : null,
    },
  };
}

const records = [bar(0), bar(1), bar(2)];
const saved = {
  evidence_id: "original",
  run_id: "run",
  status: "completed",
  bar_records: records,
  summary: { account_pnl: 145.31 },
  trades: [{ exit_price: 98 }],
};
const button = (name: string) => screen.getByRole("button", { name });

function mount(payload: unknown = saved, status = 200) {
  const fetch = vi.fn(async (path: string) => {
    if (path === "/api/backtest/results") return Response.json([]);
    expect(path).toBe("/api/backtest/results/original");
    return Response.json(payload, { status });
  });
  vi.stubGlobal("fetch", fetch);
  render(
    <MemoryRouter initialEntries={["/replay?evidence=original"]}>
      <ReplayPage />
    </MemoryRouter>,
  );
  return fetch;
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("restores recorded states and hides all later fills, marks and statistics on rewind", async () => {
  const fetch = mount();
  await screen.findByText("No executions yet.");
  expect(screen.getByTestId("visible")).toHaveTextContent(/^100$/);
  expect(screen.queryByText("STOP_EXIT")).toBeNull();
  fireEvent.click(button("Next candle"));
  expect(screen.getByText("STOP_EXIT")).toBeVisible();
  expect(screen.getByText("₹3.17")).toBeVisible();
  expect(screen.queryByText("₹4.69")).toBeNull();
  fireEvent.click(button("Previous candle"));
  expect(screen.queryByText("STOP_EXIT")).toBeNull();
  expect(screen.queryByText("₹3.17")).toBeNull();
  fireEvent.click(button("Run Full"));
  expect(screen.getByText("₹10,145.31")).toBeVisible();
  expect(screen.getByText("₹4.69")).toBeVisible();
  expect(screen.getByText("+₹188.48")).toBeVisible();
  expect(screen.getByTestId("visible")).toHaveTextContent("100,100,110");
  fireEvent.click(button("Reset"));
  expect(screen.queryByText("₹10,145.31")).toBeNull();
  expect(screen.getByText("No executions yet.")).toBeVisible();
  expect(fetch).toHaveBeenCalledTimes(2);
});

it("pauses, changes speed, stops at the end and cancels timers on reset", async () => {
  mount();
  await screen.findByText("No executions yet.");
  vi.useFakeTimers();
  fireEvent.click(button("Play"));
  act(() => vi.advanceTimersByTime(600));
  fireEvent.click(button("Pause"));
  act(() => vi.advanceTimersByTime(2000));
  expect(screen.getByText("₹3.17")).toBeVisible();
  fireEvent.click(button("Play"));
  fireEvent.change(screen.getByLabelText("Playback speed"), {
    target: { value: "4" },
  });
  act(() => vi.advanceTimersByTime(150));
  expect(screen.getByText("₹10,145.31")).toBeVisible();
  expect(button("Play")).toBeDisabled();
  fireEvent.click(button("Reset"));
  fireEvent.click(button("Play"));
  fireEvent.click(button("Reset"));
  act(() => vi.advanceTimersByTime(3000));
  expect(screen.getByText("No executions yet.")).toBeVisible();
});

it("uses ordered fill markers and bounded indicators, never signals", () => {
  expect(buildTradeMarkers(records, 0)).toEqual([]);
  expect(buildTradeMarkers(records, 1)).toMatchObject([
    { price: 100, text: "BUY 20 @ 100" },
    { price: 98, text: "STOP_EXIT 20 @ 98" },
  ]);
  expect(buildTradeMarkers(records, 2)).toHaveLength(3);
  expect(buildFastSMAData(records, 1).map((p) => p.value)).toEqual([100, 100]);
});

it("removes future zones and colors by recorded net outcome even on a price gain", () => {
  const setData = vi.fn();
  const chart = {
    addSeries: vi.fn(() => ({ setData })),
    removeSeries: vi.fn(),
  };
  const api = chart as unknown as IChartApi;
  const ref = { current: [] };
  const bars = [
    bar(0),
    { ...bar(1), executions: [buy] },
    {
      ...bar(2),
      executions: [
        {
          ...stop,
          timestamp: timestamp(2),
          event: "SELL" as const,
          price: 100.1,
          net_pnl: -1.2,
        },
      ],
    },
  ];
  renderTradeZones(api, bars, 1, ref);
  expect(chart.addSeries).not.toHaveBeenCalled();
  renderTradeZones(api, bars, 2, ref);
  expect(chart.addSeries).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({ topColor: "rgba(239,68,68,0.18)" }),
  );
  expect(setData.mock.calls[0][0]).toMatchObject([
    { value: 100 },
    { value: 100.1 },
  ]);
  renderTradeZones(api, bars, 0, ref);
  expect(chart.removeSeries).toHaveBeenCalledOnce();
});

it("explains denied access without showing private record identifiers", async () => {
  mount({ code: "forbidden", message: "private account information" }, 403);
  expect(await screen.findByRole("alert")).toHaveTextContent("Access denied");
  expect(screen.queryByText(/private account information/)).toBeNull();
  expect(screen.queryByText("Account equity")).toBeNull();
});

it.each([
  [{ code: "legacy_result", message: "Complete executions unavailable." }, 409],
  [{ ...saved, evidence_id: "different" }, 200],
  [{ ...saved, bar_records: [{ signal: "BUY" }] }, 200],
])(
  "does not fabricate results for unavailable or foreign evidence",
  async (payload, status) => {
    mount(payload, status);
    expect(await screen.findByRole("alert")).toHaveTextContent(/unavailable/);
    expect(screen.queryByText("Account equity")).toBeNull();
  },
);
