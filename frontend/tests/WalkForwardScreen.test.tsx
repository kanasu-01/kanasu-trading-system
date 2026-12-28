import { fireEvent, render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { apiRequest } from "@/api/apiClient";
import { ResearchActivities } from "@/components/ResearchActivities";
import { WalkForwardRoute } from "@/pages/WalkForwardRoute";
import { studyWalkForward } from "@/pages/studyWalkForward";

vi.mock("@/app/AppLayout", () => ({
  AppLayout: ({ header, children }: { header?: { center: ReactNode; end: ReactNode }; children: ReactNode }) => (
    <>
      <header>
        {header?.center}
        {header?.end}
      </header>
      {children}
    </>
  ),
}));
vi.mock("@/backtest/SetupForm", () => ({
  SetupForm: ({ title, endpoint, draftName }: { title: string; endpoint: string; draftName: string }) => (
    <p>
      {title} form · {endpoint} · {draftName}
    </p>
  ),
}));
vi.mock("@/pages/WfaPage", () => ({ WfaPage: () => <p>Study page</p> }));
vi.mock("@/api/apiClient", () => ({ apiRequest: vi.fn() }));

const sample = (first: string, profit: number) => ({
  first,
  last: first,
  candles: 150,
  incomplete: false,
  profit,
  return_pct: profit / 100,
  drawdown_pct: 1,
  trades: 2,
});
const result = {
  id: "walk-1",
  created: "2026-12-28T05:00:00+00:00",
  strategy_id: "strategy",
  strategy: "Morning",
  symbol: "RELIANCE",
  interval: "15m",
  timeframe: "15m",
  timezone: "Asia/Kolkata",
  capital: 10000,
  software: "abc",
  clean: true,
  figures: {
    starting_capital: 10000, final_value: 9900, combined_return_pct: -1, average_return_pct: 0,
    efficiency_pct: null, worst_part_drawdown_pct: 10, combined_drawdown_pct: 10,
    profitable_parts: 1, largest_share_pct: null, windows: 1, not_checked: 1, trades: 2,
  },
  windows: [
    {
      index: 1, status: "Checked", reason: null,
      in_sample: sample("2026-07-01T09:15:00+05:30", 600),
      out_sample: sample("2026-08-01T09:15:00+05:30", -100),
    },
    {
      index: 2, status: "Not checked", reason: "Missing candles in the in-sample part.",
      in_sample: { first: "2026-09-01T09:15:00+05:30", last: "2026-09-02T09:15:00+05:30", candles: 300, incomplete: true },
      out_sample: { first: "2026-09-03T09:15:00+05:30", last: "2026-09-04T09:15:00+05:30", candles: 150, incomplete: false },
    },
  ],
  curve: [["2026-08-01T09:15:00+05:30", 10000], ["2026-08-02T09:15:00+05:30", 9900]],
  coverage: { requested: { from: "2026-07-01", to: "2026-09-30" }, gaps: [] },
  assumptions: ["Price step: ₹0.01 assumed."],
  setup: { version: 1 },
  binding: {
    selection: {
      revision: 1,
      execution: {
        entry: { amount: "0.05", unit: "Percent" }, exit: { amount: "0.05", unit: "Percent" },
        confirmation: "Beyond", liquidate: false,
      },
    },
    values: {},
  },
};
const row = {
  evidence_id: "walk-1", created_at: result.created, symbol: "RELIANCE", timeframe: "15m",
  status: "completed",
  summary: {
    strategy: "Morning", first: "2026-07-01", last: "2026-09-30", trades: 2, drawdown_pct: 10,
    profit: -100, before_fees: true, incomplete_candles: false,
  },
};
const activity = (id: string, walk: boolean) => ({
  id, activity: id, kind: "Backtest", walk_forward: walk, state: "running",
  updated: result.created, instrument: walk ? "WALKSTOCK" : "PLAINSTOCK",
  progress: {
    stage: "Window 1 of 2", windows: 0, total_windows: 2,
    window_dates: walk ? ["Window 1: in-sample 2026-07-01 to 2026-07-31"] : undefined,
  },
});

beforeEach(() => {
  vi.mocked(apiRequest).mockImplementation(async (path) => {
    if (path === "/walk-forward/results") return [row] as never;
    if (path === "/walk-forward/results/walk-1") return result as never;
    if (path === "/activities")
      return {
        activities: [activity("plain", false), activity("walk", true)],
        jobs: [], capacity: 2, registered_ready: false, eligible: [],
      } as never;
    return { version: 0, base: 0, saved: null, values: {} } as never;
  });
});
afterEach(() => vi.clearAllMocks());

const open = (url: string) =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <WalkForwardRoute />
    </MemoryRouter>,
  );
function go(current: string, next: string) {
  fireEvent.click(screen.getByRole("button", { name: current + " ▾" }));
  fireEvent.click(
    within(screen.getByRole("navigation", { name: "Walk-Forward sections" })).getByRole("button", { name: next }),
  );
}

it("keeps the earlier Study page for its links", () => {
  for (const query of ["view=studies", "attempt=a", "trial=t&revision=r"])
    expect(studyWalkForward(new URLSearchParams(query))).toBe(true);
  expect(studyWalkForward(new URLSearchParams("result=x&section=overview"))).toBe(false);
  open("/wfa?view=studies");
  expect(screen.getByText("Study page")).toBeInTheDocument();
});

it("shows the figures of a saved result and each section", async () => {
  open("/wfa");
  expect(await screen.findByText("Combined return")).toBeInTheDocument();
  expect(screen.getByText("Profitable parts")).toBeInTheDocument();
  expect(screen.getByText("1 of 1")).toBeInTheDocument();
  expect(screen.getAllByText("Not available")).toHaveLength(2);
  go("Overview", "Windows");
  expect(screen.getAllByText("Not checked: Missing candles in the in-sample part.")).toHaveLength(2);
  go("Windows", "Data & Assumptions");
  expect(screen.getByText("Price step: ₹0.01 assumed.")).toBeInTheDocument();
  expect(screen.getByText("Retain and value")).toBeInTheDocument();
});

it("starts from the same form with its own draft", async () => {
  open("/wfa?section=start");
  expect(
    await screen.findByText("Walk-Forward form · /walk-forward/start · walk-forward-setup"),
  ).toBeVisible();
});

it("lists only Walk-Forward runs on its screen and leaves them out of Backtest", async () => {
  const view = render(
    <MemoryRouter>
      <ResearchActivities walk submitted="" />
    </MemoryRouter>,
  );
  expect(await screen.findByRole("button", { name: "Cancel Walk-Forward" })).toBeInTheDocument();
  expect(screen.getByText(/WALKSTOCK/)).toBeInTheDocument();
  expect(screen.queryByText(/PLAINSTOCK/)).not.toBeInTheDocument();
  expect(screen.getByText("Window 1: in-sample 2026-07-01 to 2026-07-31")).toBeInTheDocument();
  view.unmount();
  render(
    <MemoryRouter>
      <ResearchActivities submitted="" />
    </MemoryRouter>,
  );
  expect(await screen.findByRole("button", { name: "Cancel Backtest" })).toBeInTheDocument();
  expect(screen.queryByText(/WALKSTOCK/)).not.toBeInTheDocument();
});
