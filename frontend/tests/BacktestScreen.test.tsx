import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { apiRequest } from "@/api/apiClient";
import { getSavedBacktest } from "@/api/backtestApi";
import { BacktestScreen } from "@/backtest/BacktestScreen";
import type { Row } from "@/backtest/results";

vi.mock("@/app/AppLayout", () => ({
  AppLayout: ({ header, children }: { header: { center: ReactNode; end: ReactNode }; children: ReactNode }) => (
    <>
      <header>
        {header.center}
        {header.end}
      </header>
      {children}
    </>
  ),
}));
vi.mock("@/components/ResearchActivities", () => ({ ResearchActivities: () => null }));
vi.mock("@/backtest/SetupForm", () => ({ SetupForm: () => <p>Start form</p> }));
vi.mock("@/components/MarketEvidence", () => ({ Evidence: () => null }));
vi.mock("@/api/apiClient", () => ({ apiRequest: vi.fn() }));
vi.mock("@/api/backtestApi", () => ({ getSavedBacktest: vi.fn() }));

function row(i: number, extra: Partial<Row> = {}): Row {
  return {
    evidence_id: "result-" + i,
    created_at: new Date(Date.UTC(2026, 0, 1, 0, i)).toISOString(),
    symbol: "STOCK" + i,
    timeframe: "15m",
    status: "Success",
    summary: {
      strategy: "SMACrossOver", first: "2026-07-01", last: "2026-12-21",
      trades: i, drawdown_pct: i / 100, profit: i - 50, before_fees: true, incomplete_candles: false,
    },
    ...extra,
  };
}

function saved(id: string) {
  return {
    run_id: "run", evidence_id: id, evidence_status: "ACCEPTED", status: "Success",
    symbol: "RELIANCE", timeframe: "15m", strategy_id: "strategy", start: "2026-07-01T09:15:00+05:30",
    end: "2026-12-21T15:30:00+05:30", timezone: "Asia/Kolkata", initial_capital: 10000,
    strategy_params: {}, equity_curve: [], trades: [], bar_records: [], attempt_id: null,
    summary: {
      completed_trade_count: 0, net_profitable_trade_count: 0, net_losing_trade_count: 0,
      net_breakeven_trade_count: 0, account_pnl: 12, account_return_pct: null,
      max_equity_drawdown_pct: 1, net_profitable_trade_rate_pct: null,
    },
  } as never;
}

let rows: Row[] = [];
let kept = { version: 0, base: 0, saved: null as number | null, values: {} as object };
beforeEach(() => {
  kept = { version: 0, base: 0, saved: null, values: {} };
  vi.mocked(apiRequest).mockImplementation(async (path, init) => {
    if (path === "/backtesting/runs") return [] as never;
    if (!path.startsWith("/workspace/")) return [...rows] as never;
    if (init?.method === "PUT") {
      const sent = JSON.parse(init.body as string);
      if (sent.version !== kept.version) throw new Error("Changed elsewhere.");
      kept = { version: sent.version + 1, base: 0, saved: 1, values: sent.values };
    }
    return kept as never;
  });
  vi.mocked(getSavedBacktest).mockImplementation(async (id) => saved(id));
});
afterEach(() => {
  vi.useRealTimers();
  vi.clearAllMocks();
});

function Address() {
  return <output data-testid="address">{useLocation().search}</output>;
}
const open = (url = "/backtest") =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <BacktestScreen />
      <Address />
    </MemoryRouter>,
  );
function go(current: string, next: string) {
  fireEvent.click(screen.getByRole("button", { name: current + " ▾" }));
  fireEvent.click(within(screen.getByRole("navigation", { name: "Backtest sections" })).getByRole("button", { name: next }));
}

it("opens on Start Backtest while there is no result and offers the eleven sections", async () => {
  rows = [];
  open();
  expect(await screen.findByRole("heading", { name: "Start Backtest" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Chosen result" })).toHaveTextContent("No result yet");
  fireEvent.click(screen.getByRole("button", { name: "Start Backtest ▾" }));
  const menu = screen.getByRole("navigation", { name: "Backtest sections" });
  expect(within(menu).getAllByRole("button")).toHaveLength(11);
  fireEvent.keyDown(document, { key: "Escape" });
  expect(screen.queryByRole("navigation", { name: "Backtest sections" })).toBeNull();
  go("Start Backtest", "Trades");
  expect(screen.getByText("No result yet.", { exact: false })).toBeInTheDocument();
  expect(getSavedBacktest).not.toHaveBeenCalled();
});

it("shows the latest result and announces a newer one without switching", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  rows = [row(2), row(1)];
  open();
  expect(await screen.findByRole("heading", { name: "Overview" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Chosen result" })).toHaveTextContent("STOCK2");
  expect(screen.getByRole("button", { name: "Chosen result" })).toHaveTextContent("Latest");
  expect(await screen.findAllByText("Not recorded")).not.toHaveLength(0);
  expect(getSavedBacktest).toHaveBeenCalledWith("result-2");
  rows = [row(3), row(2), row(1)];
  await act(() => vi.advanceTimersByTimeAsync(15_000));
  expect(await screen.findByText("New result ready")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Chosen result" })).toHaveTextContent("STOCK2");
  fireEvent.click(screen.getByRole("button", { name: "Open" }));
  expect(screen.getByRole("button", { name: "Chosen result" })).toHaveTextContent("STOCK3");
  expect(screen.queryByText("New result ready")).toBeNull();
});

it("searches, sorts and pages 100 results and opens only the chosen one", async () => {
  rows = Array.from({ length: 100 }, (_, i) => row(99 - i));
  open("/backtest?section=past");
  expect(await screen.findByText("100 results · page 1 of 7")).toBeInTheDocument();
  const bodyRows = () => screen.getAllByRole("row").slice(1);
  expect(bodyRows()).toHaveLength(15);
  expect(bodyRows()[0]).toHaveTextContent("STOCK99");
  fireEvent.click(screen.getByRole("button", { name: "Profit" }));
  fireEvent.click(screen.getByRole("button", { name: "Profit ↓" }));
  expect(bodyRows()[0]).toHaveTextContent("STOCK0");
  expect(bodyRows()[0]).toHaveTextContent("before fees");
  fireEvent.change(screen.getByLabelText("Search past results"), { target: { value: "stock42" } });
  expect(bodyRows()).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "SMACrossOver · STOCK42 · 15m" }));
  expect(await screen.findByRole("heading", { name: "Overview" })).toBeInTheDocument();
  expect(screen.getByTestId("address")).toHaveTextContent("evidence=result-42");
  expect(getSavedBacktest).toHaveBeenLastCalledWith("result-42");
  go("Overview", "Past Results");
  expect(screen.getByLabelText("Search past results")).toHaveValue("stock42");
});

it("offers the eight newest results in the result box", async () => {
  rows = Array.from({ length: 12 }, (_, i) => row(11 - i));
  open("/backtest?evidence=result-3&section=details");
  await screen.findByRole("heading", { name: "Details" });
  fireEvent.click(await screen.findByRole("button", { name: "Chosen result" }));
  expect(screen.getAllByRole("listitem")).toHaveLength(8);
  fireEvent.click(screen.getByRole("button", { name: "See all 12 in Past Results" }));
  expect(screen.getByText("12 results · page 1 of 1")).toBeInTheDocument();
});

it("keeps the Past Results sort, filter and search when opened from the result box", async () => {
  rows = Array.from({ length: 40 }, (_, i) =>
    row(39 - i, i % 2 ? { summary: { ...row(39 - i).summary!, strategy: "Other" } } : {}),
  );
  open("/backtest?section=past");
  await screen.findByText("40 results · page 1 of 3");
  const search = () => screen.getByLabelText("Search past results");
  const seeAll = (typed?: string) => {
    fireEvent.click(screen.getByRole("button", { name: "Chosen result" }));
    if (typed) fireEvent.change(screen.getByLabelText("Search results"), { target: { value: typed } });
    fireEvent.click(screen.getByRole("button", { name: "See all 40 in Past Results" }));
  };
  fireEvent.click(screen.getByRole("button", { name: "Profit" }));
  fireEvent.click(screen.getByRole("button", { name: "Profit ↓" }));
  fireEvent.change(screen.getByLabelText("Strategy"), { target: { value: "Other" } });
  fireEvent.change(search(), { target: { value: "stock1" } });
  go("Past Results", "Details");

  seeAll();
  expect(search()).toHaveValue("stock1");
  expect(screen.getByLabelText("Strategy")).toHaveValue("Other");
  expect(screen.getByRole("button", { name: "Profit ↑" })).toBeInTheDocument();

  go("Past Results", "Details");
  seeAll("stock2");
  expect(search()).toHaveValue("stock2");
  expect(screen.getByLabelText("Strategy")).toHaveValue("Other");
  expect(screen.getByRole("button", { name: "Profit ↑" })).toBeInTheDocument();
});

it("keeps the Past Results settings after leaving the page or reloading", async () => {
  rows = Array.from({ length: 40 }, (_, i) =>
    row(39 - i, i % 2 ? { summary: { ...row(39 - i).summary!, strategy: "Other" } } : {}),
  );
  const first = open("/backtest?section=past");
  await screen.findByText("40 results · page 1 of 3");
  fireEvent.click(screen.getByRole("button", { name: "Profit" }));
  fireEvent.click(screen.getByRole("button", { name: "Profit ↓" }));
  fireEvent.change(screen.getByLabelText("Strategy"), { target: { value: "Other" } });
  fireEvent.change(screen.getByLabelText("Search past results"), { target: { value: "stock1" } });
  const chosen = { query: "stock1", strategy: "Other", sort: "profit", down: false, page: 0 };
  await waitFor(() => expect(kept.values).toEqual(chosen));
  first.unmount();

  // Another tab saved meanwhile: the next change still gets through.
  open("/backtest?section=past");
  await waitFor(() => expect(screen.getByLabelText("Search past results")).toHaveValue("stock1"));
  expect(screen.getByLabelText("Strategy")).toHaveValue("Other");
  expect(screen.getByRole("button", { name: "Profit ↑" })).toBeInTheDocument();
  kept = { ...kept, version: kept.version + 5 };
  fireEvent.change(screen.getByLabelText("Search past results"), { target: { value: "stock3" } });
  await waitFor(() => expect(kept.values).toEqual({ ...chosen, query: "stock3" }));
});

it("still lists Past Results when the saved settings cannot be read or written", async () => {
  rows = [row(2), row(1)];
  vi.mocked(apiRequest).mockImplementation(async (path) => {
    if (path.startsWith("/workspace/")) throw new Error("Unavailable");
    return [...rows] as never;
  });
  open("/backtest?section=past");
  await screen.findByText("2 results · page 1 of 1");
  fireEvent.change(screen.getByLabelText("Search past results"), { target: { value: "stock1" } });
  expect(screen.getByText("1 results · page 1 of 1")).toBeInTheDocument();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("counts only closed trades as profit and lists an open position on its own", async () => {
  rows = [row(1)];
  const base = saved("result-1") as unknown as { summary: object };
  vi.mocked(getSavedBacktest).mockResolvedValue({
    ...base,
    summary: { ...base.summary, account_pnl: 200, net_realized_pnl: 0 },
    standalone: {
      before_fees: true, assumptions: [], coverage: {},
      open_position: {
        quantity: 10, entry_price: 1400, last_price: 1420, unrealized_pnl: 200,
        priced_at: "2026-12-21T15:15:00+05:30",
      },
    },
  } as never);
  open();
  const tile = async (label: string) => (await screen.findByText(label)).parentElement!;
  expect(await tile("Profit before fees")).toHaveTextContent("₹0.00");
  expect(await tile("Profit before fees")).not.toHaveTextContent("200");
  expect(await tile("Open position (not sold)")).toHaveTextContent(/10 shares.*200\.00 open profit/);
});

it("tries a failed result row once more", async () => {
  rows = [row(1, { summary: null })];
  let calls = 0;
  vi.mocked(apiRequest).mockImplementation(async (path: string) => {
    if (path === "/backtest/result-rows") return [...rows] as never;
    if (path === "/backtesting/runs") return [] as never;
    if (++calls === 1) throw new Error("clash");
    return row(1).summary as never;
  });
  open("/backtest?section=past");
  expect(await screen.findByText(/before fees/)).toBeInTheDocument();
  expect(calls).toBe(2);
});

const heading = {
  id: "11111111-1111-1111-1111-111111111111", name: "RSI-2 · NIFTY 50 · 1d", stock_list: "NIFTY 50",
  list_date: "2026-12-31", first: "2016-01-01", last: "2025-12-31", started: "2026-06-01T00:00:00+00:00",
  stocks: 3, finished: 3, done: 2, waiting: 0, failed: 1, stopped: 0, results: ["result-1", "result-2"],
};

function withRun() {
  vi.mocked(apiRequest).mockImplementation(async (path) => {
    if (path === "/backtest/result-rows") return [...rows] as never;
    if (path === "/backtesting/runs") return [heading] as never;
    if (path.startsWith("/backtesting/runs/"))
      return {
        ...heading,
        totals: { tested: 1, in_profit: 0, trades: 1, average_return_pct: 1, median_return_pct: 1 },
        rows: [{
          instrument: "a", symbol: "STOCK1", state: "completed", evidence: "result-1", reason: null,
          figures: {
            first: "2016-01-01", last: "2025-12-31", days: 10, trades: 1, won: 1, lost: 0,
            average_return_pct: 1, profit: 5, drawdown_pct: 0.1, incomplete_candles: false,
          },
        }],
      } as never;
    return kept as never;
  });
}

it("lists a run of several stocks once and goes from its table to a stock and back", async () => {
  rows = [row(2), row(1), row(0)];
  withRun();
  open("/backtest?section=past");
  // The run stands for its two stocks; the single result stays.
  expect(await screen.findByText("2 results · page 1 of 1")).toBeInTheDocument();
  expect(screen.getByText("3 stocks · 2 done · 0 waiting · 1 failed")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /STOCK2/ })).toBeNull();
  expect(screen.getByRole("button", { name: "SMACrossOver · STOCK0 · 15m" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "RSI-2 · NIFTY 50 · 1d" }));
  fireEvent.click(await screen.findByRole("button", { name: "STOCK1" }));
  expect(await screen.findByRole("heading", { name: "Overview" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Chosen result" })).toHaveTextContent("RSI-2 · NIFTY 50 · 1d · STOCK1");
  fireEvent.click(screen.getByRole("button", { name: "‹ All stocks of RSI-2 · NIFTY 50 · 1d" }));
  expect(await screen.findByRole("heading", { name: "Results for all stocks" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "‹ All past results" }));
  expect(screen.getByText("2 results · page 1 of 1")).toBeInTheDocument();
});

it("opens on the table of all stocks when the latest result is a run", async () => {
  rows = [row(2), row(1), row(0)];
  withRun();
  open();
  expect(await screen.findByRole("heading", { name: "Results for all stocks" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Chosen result" })).toHaveTextContent("RSI-2 · NIFTY 50 · 1d");
  expect(getSavedBacktest).not.toHaveBeenCalled();
  expect(screen.queryByText("New result ready")).toBeNull();
  // Back on the list, the box still names the run.
  fireEvent.click(screen.getByRole("button", { name: "‹ All past results" }));
  expect(screen.getByRole("button", { name: "Chosen result" })).toHaveTextContent("RSI-2 · NIFTY 50 · 1d");
});
