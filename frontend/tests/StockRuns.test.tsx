import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { apiRequest } from "@/api/apiClient";
import { StockRuns } from "@/backtest/StockRuns";
import { download } from "@/lib/csv";

vi.mock("@/api/apiClient", () => ({ apiRequest: vi.fn() }));
vi.mock("@/lib/csv", () => ({ download: vi.fn() }));

const heading = {
  id: "run-1", name: "NIFTY list", stock_list: "NIFTY 50", list_date: "2026-12-31",
  first: "2016-12-30", last: "2025-12-31", started: "2026-12-31T04:00:00+00:00", stocks: 2, finished: 2,
  done: 1, waiting: 0, failed: 1, stopped: 0, results: ["evidence-a"],
};
const table = {
  ...heading,
  totals: { tested: 1, in_profit: 1, trades: 4, average_return_pct: 1.25, median_return_pct: 1.5 },
  rows: [
    {
      instrument: "a", symbol: "AAA", state: "completed", evidence: "evidence-a", reason: null,
      figures: {
        first: "2017-01-02", last: "2025-12-31", days: 2200, trades: 4, won: 3, lost: 1,
        average_return_pct: 1.25, profit: 500, drawdown_pct: 0.4, incomplete_candles: false,
      },
    },
    {
      instrument: "b", symbol: "BBB", state: "failed", evidence: null,
      reason: "Insufficient data to evaluate.", figures: null,
    },
  ],
};

beforeEach(() => {
  vi.mocked(apiRequest).mockImplementation(async () => table as never);
});

it("shows every stock in one table, opens one and saves them all", async () => {
  const open = vi.fn();
  render(<StockRuns selected="run-1" back={vi.fn()} backLabel="All past results" open={open} />);
  fireEvent.click(await screen.findByRole("button", { name: "AAA" }));
  expect(open).toHaveBeenCalledWith("evidence-a");
  expect(screen.getByText("Insufficient data to evaluate.")).toBeInTheDocument();
  expect(screen.getByText(/past results can look better than they were/)).toBeInTheDocument();
  expect(screen.getByText(/Stocks tested 1 · In profit 1 · Trades 4/)).toBeInTheDocument();
  expect(screen.getByText("2 stocks · 1 done · 0 waiting · 1 failed")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Stop" })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Download CSV" }));
  const [, lines] = vi.mocked(download).mock.calls[0];
  expect(lines).toHaveLength(3);
  expect(lines[2][0]).toBe("BBB");
});

it("shows the Walk-Forward figures of every stock", async () => {
  const walked = {
    ...table,
    totals: { ...table.totals, windows: 8, profitable_windows: 5 },
    rows: [
      {
        ...table.rows[0],
        evidence: "walk-a",
        figures: {
          first: "2016-01-01", last: "2025-12-31", trades: 12, combined_return_pct: 6.5,
          average_return_pct: 0.8, efficiency_pct: null, worst_part_drawdown_pct: 2.25,
          profitable_parts: 5, windows: 8, incomplete_candles: false,
        },
      },
    ],
  };
  vi.mocked(apiRequest).mockImplementation(async () => walked as never);
  const open = vi.fn();
  render(<StockRuns walk selected="run-1" back={vi.fn()} backLabel="All past results" open={open} />);
  fireEvent.click(await screen.findByRole("button", { name: "AAA" }));
  expect(open).toHaveBeenCalledWith("walk-a");
  expect(screen.getByText("5 of 8")).toBeInTheDocument();
  expect(screen.getByText("Not available")).toBeInTheDocument();
  expect(screen.getByText(/Profitable windows 5 of 8/)).toBeInTheDocument();
  expect(vi.mocked(apiRequest).mock.calls.some(([path]) => path === "/walk-forward/runs/run-1")).toBe(true);
});
