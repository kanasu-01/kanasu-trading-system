import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { BacktestPlan, type Plan } from "@/components/BacktestPlan";

const request = {
  instrument_id: "NSE-ABC",
  symbol: "ABC",
  timeframe: "5m",
  strategy_id: "5f728b33-d49e-41d5-afd6-65620ac46a02",
  start: "2026-01-05T09:30:00+05:30",
  end: "2026-01-05T12:00:00+05:30",
  timezone: "Asia/Kolkata",
  initial_capital: 10000,
  strategy_params: {
    identity: "5f728b33-d49e-41d5-afd6-65620ac46a02",
    revision: 1,
  },
};
const plan: Plan = {
  study: "study",
  tests: [request, { ...request, symbol: "DEF" }],
};

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

it("requires an explicit ready subset and reuses the request identity after a lost response", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ version: 0, values: {} }))
    .mockResolvedValueOnce(
      Response.json({
        preview: "a".repeat(64),
        total: 2,
        ready: 1,
        tests: [
          {
            ...request,
            id: 0,
            state: "Ready",
            capital: 10000,
            resolution: "5m",
          },
          {
            ...request,
            id: 1,
            symbol: "DEF",
            state: "Blocked",
            reason: "Missing history",
            capital: 10000,
            resolution: "5m",
          },
        ],
      }),
    )
    .mockRejectedValueOnce(new Error("Connection interrupted"))
    .mockResolvedValueOnce(Response.json({ id: "batch" }));
  vi.stubGlobal("fetch", fetch);
  const submitted = vi.fn();
  render(
    <MemoryRouter>
      <BacktestPlan plan={plan} load={vi.fn()} submitted={submitted} />
    </MemoryRouter>,
  );
  const start = screen.getByRole("button", { name: "Start Backtest" });
  expect(start).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Check readiness" }));
  expect(await screen.findByText("Missing history")).toBeVisible();
  expect(start).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: /test 1/i }));
  fireEvent.click(start);
  await waitFor(() => expect(start).toBeEnabled());
  fireEvent.click(start);
  await waitFor(() => expect(submitted).toHaveBeenCalledWith("batch"));
  const first = fetch.mock.calls[2][1];
  const second = fetch.mock.calls[3][1];
  expect(new Headers(first.headers).get("X-Request-ID")).toBe(
    new Headers(second.headers).get("X-Request-ID"),
  );
  expect(JSON.parse(second.body).selected).toEqual([0]);
});
