import { afterEach, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { ResearchActivities } from "@/components/ResearchActivities";

afterEach(() => vi.unstubAllGlobals());

const row = {
  id: "dc6693ab-d22d-44fd-9353-0e25f9b6daf0",
  activity: "root",
  state: "running",
  kind: "WFA",
  revision: "revision-1",
  updated: "2026-01-10T01:00:00Z",
  progress: {
    stage: "Simulating",
    windows: 2,
    total_windows: 5,
    bars: 4,
    total_bars: 15,
    phase: "OOS",
  },
};
const view = {
  capacity: 2,
  activities: [row],
  jobs: [],
  eligible: [],
  registered_ready: true,
};
const json = (payload: unknown) => Response.json(payload);

it("shows the exact blocked Backtest periods without a result link", async () => {
  vi.stubGlobal("fetch", vi.fn(() => json({
    ...view,
    activities: [{
      ...row, kind: "Backtest", state: "failed", reason: "Required historical candles remain missing.",
      progress: { gaps: [{
        period: "warm-up", interval: "15m",
        start: "2026-01-09T09:15:00+05:30", end: "2026-01-09T09:30:00+05:30",
      }] },
    }],
  })));
  render(<MemoryRouter><ResearchActivities submitted="" open={vi.fn()} /></MemoryRouter>);
  expect(await screen.findByText("Missing historical periods (1)")).toBeVisible();
  expect(screen.getByText(/warm-up · 15m · .*09:15.*09:30/)).toBeVisible();
  expect(screen.queryByText("Open result")).toBeNull();
});

it("shows actual WFA progress, requests a stop and waits for the recorded outcome", async () => {
  let state = "running";
  const fetch = vi.fn((_url: string, init: RequestInit) => {
    if (init.method === "POST") state = "stopping";
    return json({ ...view, activities: [{ ...row, state }] });
  });
  vi.stubGlobal("fetch", fetch);
  render(
    <MemoryRouter>
      <ResearchActivities submitted="" open={vi.fn()} />
    </MemoryRouter>,
  );
  expect(await screen.findByText(/2\/5 windows/)).toHaveTextContent(
    "OOS 4/15 bars",
  );
  vi.stubGlobal("confirm", () => true);
  fireEvent.click(screen.getByRole("button", { name: "Cancel WFA" }));
  expect(await screen.findByText(/stopping/)).toBeVisible();
  expect(fetch).toHaveBeenCalledWith(
    "/api/activities/" + row.id + "/cancel",
    expect.objectContaining({ method: "POST" }),
  );
  expect(screen.queryByText(/cancelled/i)).toBeNull();
});

it("restores completed results without a new execution and opens only the requested result", async () => {
  const open = vi.fn();
  const fetch = vi.fn(() =>
    json({
      ...view,
      activities: [
        { ...row, kind: "Backtest", state: "completed", evidence: "ev" },
      ],
    }),
  );
  vi.stubGlobal("fetch", fetch);
  render(
    <MemoryRouter>
      <ResearchActivities submitted="" open={open} />
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByText("Open result"));
  expect(open).toHaveBeenCalledWith("ev");
  expect(fetch).toHaveBeenCalledTimes(1);
});

it("uses explicit resume with a fresh attempt ID for an interrupted WFA", async () => {
  const fetch = vi.fn(() =>
    json({ ...view, activities: [{ ...row, state: "interrupted" }] }),
  );
  vi.stubGlobal("fetch", fetch);
  render(
    <MemoryRouter>
      <ResearchActivities submitted="" open={vi.fn()} />
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByText("Resume incomplete WFA"));
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      "/api/activities/" + row.id + "/retry",
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({
          "X-Request-ID": expect.any(String),
        }),
      }),
    ),
  );
});

it("shows a run of several stocks as one entry and keeps its table on screen", async () => {
  const run = {
    id: "run-1", name: "NIFTY list", stock_list: "NIFTY 50", list_date: "2026-12-31",
    first: "2016-01-01", last: "2025-12-31", started: "2026-12-31T04:00:00+00:00", stocks: 3, finished: 1,
    done: 1, waiting: 2, failed: 0, stopped: 0, results: ["evidence-a"],
  };
  const stock = (id: string, extra: object) => ({
    ...row, id, activity: id, kind: "Backtest", run: "run-1", progress: {}, ...extra,
  });
  const fetch = vi.fn(() => json({
    ...view,
    activities: [stock("a", { state: "completed", evidence: "evidence-a" }), stock("b", { state: "queued" })],
  }));
  vi.stubGlobal("fetch", fetch);
  const open = vi.fn();
  const openRun = vi.fn();
  render(
    <MemoryRouter>
      <ResearchActivities submitted="a" open={open} runs={[run]} openRun={openRun} />
    </MemoryRouter>,
  );
  expect(await screen.findByText("3 stocks · 1 done · 2 waiting · 0 failed")).toBeVisible();
  expect(screen.getAllByRole("article")).toHaveLength(1);
  expect(screen.getByRole("button", { name: "Stop" })).toBeEnabled();
  fireEvent.click(screen.getByRole("button", { name: "Open all stocks" }));
  expect(openRun).toHaveBeenCalledWith("run-1");
  expect(open).not.toHaveBeenCalled();
});
