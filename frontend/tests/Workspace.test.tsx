import {
  act,
  fireEvent,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, it, expect, vi } from "vitest";
import { RecordsTable } from "@/components/RecordsTable";
import { StatusBar } from "@/app/StatusBar";
import { System, type Status } from "@/diagnostics/system";
import { WfaPage } from "@/pages/WfaPage";
import { money, gain, marketTime, rate } from "@/lib/display";
import { InstrumentSelect } from "@/components/InstrumentSelect";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it("formats signed financial changes, Indian amounts, zero and missing records separately", () => {
  expect(money(100000)).toBe("₹1,00,000.00");
  expect(gain(-112.35)).toBe("-₹112.35");
  expect(gain(4)).toBe("+₹4.00");
  expect(money(0)).toBe("₹0.00");
  expect(money(null)).toBe("N/A");
  expect(rate(undefined)).toBe("N/A");
  expect(marketTime("2026-12-11T10:00:00Z")).toBe("11 Dec 2026, 15:30:00 IST");
  expect(marketTime("2026-12-11T15:30:00")).toBe("11 Dec 2026, 15:30:00 IST");
});
it("sorts and searches beyond page one, reconciles totals, inspects and exports only matching records", async () => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  let csv = "";
  const capture = vi.fn();
  vi.stubGlobal(
    "Blob",
    class {
      constructor(content: string[]) {
        csv = content.join("");
      }
    },
  );
  vi.stubGlobal("URL", {
    createObjectURL: () => "blob:test",
    revokeObjectURL: vi.fn(),
  });
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(capture);
  const rows = Array.from({ length: 10000 }, (_, index) => ({
    symbol: index >= 9998 ? "=TEST" : "B",
    amount: index === 0 ? null : index + 0.005,
  }));
  render(
    <RecordsTable
      rows={rows}
      dataset="Evidence 123"
      name="Trades"
      columns={[
        { label: "Instrument", get: (r) => r.symbol },
        { label: "Net (INR)", type: "change", get: (r) => r.amount, sum: true },
      ]}
    />,
  );
  expect(screen.getAllByRole("row")).toHaveLength(26);
  expect(screen.getByText(/Matching Net/)).toHaveTextContent("N/A");
  fireEvent.click(screen.getByText("Next"));
  expect(screen.getByText("Inspect 26")).toBeVisible();
  const sort = screen.getByRole("button", { name: /Net/ });
  fireEvent.click(sort);
  fireEvent.click(sort);
  expect(screen.getAllByRole("row")[1]).toHaveTextContent("Inspect 10000");
  fireEvent.change(screen.getByLabelText("Filter Trades by"), {
    target: { value: "0" },
  });
  fireEvent.change(screen.getByLabelText("Search Trades"), {
    target: { value: "tEsT" },
  });
  expect(await screen.findByText("2 of 10000 records")).toBeVisible();
  expect(screen.getByText(/Matching Net/)).toHaveTextContent("+₹19,997.01");
  fireEvent.click(screen.getByText("Inspect 10000"));
  expect(screen.getByRole("dialog")).toHaveTextContent("Evidence 123");
  fireEvent.click(screen.getByLabelText("Close"));
  // Keep the download URL mock installed until the deferred cleanup completes.
  vi.useFakeTimers();
  try {
    fireEvent.click(screen.getByText("Export matching CSV"));
    vi.advanceTimersByTime(1000);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:test");
  } finally {
    vi.useRealTimers();
  }
  expect(capture).toHaveBeenCalledOnce();
  expect(csv.split("\r\n")).toHaveLength(3);
  expect(csv).toContain(
    '"Evidence 123","Instrument · contains test · 2 of 10000","\'=TEST","9999.005"',
  );
});
it("keeps the recorded selection when filtering by exchange and reports no matches", () => {
  const choose = vi.fn();
  render(
    <InstrumentSelect
      historical
      symbols={[
        { symbol: "ABC", exchange: "BSE" },
        { symbol: "RELIANCE", exchange: "NSE" },
      ]}
      value="ABC"
      choose={choose}
    />,
  );
  const filter = screen.getByLabelText("Filter instruments");
  fireEvent.change(filter, { target: { value: "nSe re" } });
  expect(screen.getByText("NSE · RELIANCE")).toBeVisible();
  fireEvent.change(filter, { target: { value: "UNKNOWN" } });
  expect(screen.getByRole("status")).toHaveTextContent("No matches");
  expect(screen.getByLabelText("Symbol")).toHaveValue("ABC");
  expect(choose).not.toHaveBeenCalled();
});
it("withdraws current claims when disconnected and labels last confirmed data", () => {
  const status: Status = {
    checked: 1800000000,
    services: [
      {
        name: "Backtesting",
        detail: "2 running · 1 queued",
        state: "Operational",
        last: null,
      },
      {
        name: "Live Market Data",
        detail: "Connected · outdated update",
        state: "Degraded",
        last: 1799999900,
      },
    ],
  };
  const view = (stale: boolean) => (
    <MemoryRouter>
      <System.Provider
        value={{
          status,
          state: "Degraded",
          stale,
          offline: stale,
          busy: false,
          refresh: vi.fn(),
        }}
      >
        <StatusBar />
      </System.Provider>
    </MemoryRouter>
  );
  const page = render(view(false));
  expect(screen.getByText(/stale data/)).toBeVisible();
  expect(
    screen.getByText(/Backtesting · 2 running/, { selector: "span" }),
  ).toBeVisible();
  page.rerender(view(true));
  expect(screen.getByText("Backtesting · Unknown")).toBeVisible();
  expect(screen.getByText(/Backtesting · 2 running/)).not.toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: /Status details/ }));
  expect(screen.getByText(/Last confirmed/)).toHaveTextContent(
    marketTime(status.checked),
  );
  expect(screen.getByText(/Backtesting · 2 running/)).toBeVisible();
});
const id = "dc6693ab-d22d-44fd-9353-0e25f9b6daf0";
const old = "dc6693ab-d22d-44fd-9353-0e25f9b6daf1";
const detail = (key: string) => ({
  kind: "WFA",
  state: "completed",
  updated: "2026-01-02T09:00:00Z",
  id: key,
  progress: {},
  attempts: [],
  results: {
    trial: { outcome: "QUALIFIED", decision: key, result: "artifact-" + key },
  },
});
const overview = {
  activities: [detail(id)],
  jobs: [],
  eligible: [],
  capacity: 1,
  registered_ready: true,
};
it("opens the exact historical WFA attempt and ignores late detail responses without executing", async () => {
  let finish!: (result: Response) => void;
  const fetch = vi.fn((url: string) =>
    url.endsWith(old)
      ? new Promise<Response>((resolve) => {
          finish = resolve;
        })
      : Response.json(url.endsWith(id) ? detail(id) : overview),
  );
  vi.stubGlobal("fetch", fetch);
  render(
    <MemoryRouter initialEntries={["/wfa?attempt=" + old]}>
      <WfaPage />
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByText("View attempts"));
  expect(await screen.findByText(new RegExp("artifact-" + id))).toBeVisible();
  await act(async () => finish(Response.json(detail(old))));
  expect(screen.queryByText(new RegExp("artifact-" + old))).toBeNull();
  expect(
    fetch.mock.calls.every(
      (args) => !((args as unknown[])[1] as RequestInit)?.method,
    ),
  ).toBe(true);
});
it("offers only currently eligible trials, keeps selection scoped and requires explicit submission", async () => {
  const jobs = ["a", "b", "c"].map((trial) => ({
    id: trial,
    trial,
    revision: "R1",
    state: "SUCCEEDED",
    instrument: "RELIANCE",
    progress: {},
    disposition: "QUALIFIED",
  }));
  const post = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init: RequestInit) => {
      if (init.method === "POST") post(url, JSON.parse(String(init.body)));
      return Response.json({ ...overview, jobs, eligible: ["a", "c"] });
    }),
  );
  render(
    <MemoryRouter initialEntries={["/wfa"]}>
      <WfaPage />
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByText(/Study R1/));
  const region = within(
    screen.getByRole("region", { name: "Research activities" }),
  );
  expect(region.queryByLabelText("Select for WFA b")).toBeNull();
  fireEvent.click(region.getByLabelText("Select for WFA a"));
  fireEvent.click(region.getByLabelText("Select for WFA c"));
  expect(post).not.toHaveBeenCalled();
  fireEvent.click(region.getByText("Start WFA (2)"));
  await waitFor(() =>
    expect(post).toHaveBeenCalledWith("/api/activities/wfa", {
      revision: "R1",
      trials: ["a", "c"],
    }),
  );
  expect(post).toHaveBeenCalledOnce();
});
