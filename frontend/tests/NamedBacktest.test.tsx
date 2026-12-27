import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { SessionContext, type Forms } from "@/auth/session";
import NamedBacktest from "@/pages/NamedBacktest";
import { NamedSetups } from "@/strategies/NamedSetups";

vi.mock("@/app/AppLayout", () => ({
  AppLayout: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/components/ResearchActivities", () => ({ ResearchActivities: () => null }));
vi.mock("@/components/SavedBacktests", () => ({ SavedBacktests: () => null }));

afterEach(() => vi.unstubAllGlobals());

it("offers four launch controls and sends only the saved setup and dates", async () => {
  const requests: object[] = [];
  const setup = {
    name: "SMACrossOver 15m", strategy: "strategy", setup: "setup", version: 2, revision: 1,
    exchange: "NSE", symbol: "RELIANCE", execution_symbol: "RELIANCE",
    interval: "15m", capital: 10000, values: { fast: "21", slow: "50" },
    settings: {
      resolution: "5m", confirmation: "Beyond", liquidate: false,
      entry: { amount: "0", unit: "Zero" }, exit: { amount: "0", unit: "Zero" },
      charges: { name: "Example profile" },
    },
  };
  vi.stubGlobal("fetch", vi.fn(async (url: string, opts: RequestInit) => {
    if (url.endsWith("/setups/start")) {
      requests.push(JSON.parse(String(opts.body)));
      return Response.json({ activity: "job" }, { status: 202 });
    }
    return Response.json([setup]);
  }));
  function Workspace() {
    const [forms, set] = useState<Forms>({});
    return (
      <SessionContext.Provider value={{
        owner: null, forms, warning: false, saving: false,
        login: vi.fn(), logout: vi.fn(), passwordChanged: vi.fn(), save: vi.fn(), reload: vi.fn(),
        edit: (key, values) => set({ [key]: { values, version: 0 } }),
      }}>
        <NamedBacktest />
      </SessionContext.Provider>
    );
  }
  render(<MemoryRouter><Workspace /></MemoryRouter>);
  await screen.findByRole("option", { name: /SMACrossOver 15m.*RELIANCE/ });
  const form = within(screen.getByRole("group", { name: "Configuration" }));
  expect(form.getAllByRole("combobox")).toHaveLength(1);
  expect(form.getAllByRole("button")).toHaveLength(1);
  fireEvent.change(form.getByLabelText("Select strategy"), { target: { value: "strategy/setup/2" } });
  expect(form.getByText(/Results show Profit before fees/)).toBeInTheDocument();
  expect(form.queryByText(/Example profile|charges/i)).toBeNull();
  expect(form.getByText("fast 21 · slow 50")).toBeInTheDocument();
  fireEvent.change(form.getByLabelText("From date"), { target: { value: "2026-01-05" } });
  fireEvent.change(form.getByLabelText("To date"), { target: { value: "2026-01-09" } });
  fireEvent.click(form.getByRole("button", { name: "Start Backtest" }));
  await screen.findByText(/Backtest accepted/);
  expect(requests).toEqual([{
    strategy: "strategy", setup: "setup", version: 2, first: "2026-01-05", last: "2026-01-09",
  }]);
});

it("uses the shared listing picker and saves the market settings with the named setup", async () => {
  const requests: object[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, opts: RequestInit) => {
    if (opts.method === "PUT") {
      requests.push(JSON.parse(String(opts.body)));
      return Response.json({ revision: 1 });
    }
    if (url === "/api/strategies") {
      return Response.json([{
        id: "strategy", version: 1,
        record: {
          name: "SMACrossOver", state: "Current", setups: {},
          revisions: [{ definition: { execution_mode: "Same instrument", rules: {}, parameters: [] } }],
        },
      }]);
    }
    if (url === "/api/market?historical=true") {
      return Response.json({ items: [{
        id: "NSE-EQ-RELIANCE", symbol: "RELIANCE", name: "Reliance Industries",
        exchange: "NSE", kind: "Equity", start: "2026-01-05",
      }] });
    }
    return Response.json({ version: 0, values: { profiles: [] } });
  }));
  render(<MemoryRouter><NamedSetups id="strategy" /></MemoryRouter>);
  fireEvent.change(await screen.findByLabelText("Setup name"), { target: { value: "RELIANCE 15m" } });
  fireEvent.change(screen.getByLabelText("Exchange"), { target: { value: "NSE" } });
  fireEvent.change(screen.getByLabelText("Signal instrument"), { target: { value: "rel" } });
  fireEvent.click(await screen.findByRole("option", { name: /RELIANCE · NSE Equity/ }));
  expect(screen.queryByLabelText("Execution instrument")).toBeNull();
  fireEvent.change(screen.getByLabelText("Signal timeframe"), { target: { value: "15m" } });
  fireEvent.change(screen.getByLabelText("Starting capital (INR)"), { target: { value: "10000" } });
  fireEvent.click(screen.getByRole("button", { name: "Save setup" }));
  await waitFor(() => expect(requests).toHaveLength(1));
  expect(requests[0]).toMatchObject({
    version: 1, values: {
      name: "RELIANCE 15m", revision: 1, exchange: "NSE", signal: "NSE-EQ-RELIANCE",
      interval: "15m", capital: 10000, settings: { resolution: "15m" },
    },
  });
});
