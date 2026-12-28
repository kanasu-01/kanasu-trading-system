import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/apiClient";
import { paperApi, type PaperSetup, type PaperView } from "@/api/paperViewApi";
import { PaperTradingPage } from "@/pages/PaperTradingPage";

vi.mock("@/api/paperViewApi", () => ({
  paperApi: {
    view: vi.fn(),
    startMoney: vi.fn(),
    switchAll: vi.fn(),
    switchSetup: vi.fn(),
    sellNow: vi.fn(),
  },
}));
vi.mock("@/components/ChartViews", () => ({
  CandleChart: ({ symbol }: { symbol: string }) => <p>Chart of {symbol}</p>,
}));
vi.mock("@/app/AppLayout", () => ({
  AppLayout: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const api = vi.mocked(paperApi);

const setup: PaperSetup = {
  id: "one",
  strategy_name: "Morning",
  name: "RELIANCE 15m",
  instrument: "NSE-EQ-RELIANCE",
  symbol: "RELIANCE",
  interval: "15m",
  candle: "15m",
  stoploss: false,
  intraday: true,
  on: true,
  selling: false,
  status: "Holding",
  reason: "Market closed",
  price: 105,
  price_at: "2026-01-06T09:20:00+05:30",
  price_old: true,
  position: {
    quantity: 3,
    entry_price: 100,
    entry_time: "2026-01-06T09:16:00+05:30",
    stop: null,
    target: null,
  },
  profit: 15,
};

const view: PaperView = {
  now: "2026-01-06T16:00:00+05:30",
  on: true,
  account: {
    opened: true,
    problem: "",
    starting: 100000,
    cash: 99700,
    unsettled: 0,
    reserved: 0,
    available: 99700,
    total: 100015,
    today: 15,
    old: true,
  },
  connection: "Market closed",
  setups: [setup],
  orders: [],
  trades: [],
  days: [
    {
      day: "2026-01-06",
      items: [{ at: "2026-01-06T09:00:00+05:30", text: "RELIANCE 15m turned on." }],
    },
  ],
  assumptions: ["Profit is before fees."],
};

function open(locked = false) {
  render(
    <MemoryRouter>
      <PaperTradingPage locked={locked} />
    </MemoryRouter>,
  );
}

const card = () => within(screen.getByRole("group", { name: "RELIANCE 15m" }));

beforeEach(() => {
  vi.restoreAllMocks();
  api.view.mockReset().mockResolvedValue(view);
  api.switchAll.mockReset().mockResolvedValue({ ...view, on: false });
  api.switchSetup.mockReset().mockResolvedValue(view);
  api.sellNow.mockReset().mockResolvedValue(view);
  api.startMoney.mockReset().mockResolvedValue(view);
});

describe("Paper Trading screen", () => {
  it("shows each setup, marks old prices and changes nothing by being opened", async () => {
    open();
    await screen.findByRole("group", { name: "RELIANCE 15m" });
    expect(screen.getByText(/Simulated · Before fees · No real order/)).toBeVisible();
    expect(card().getByText(/No stop-loss/)).toBeVisible();
    expect(card().getByText(/Old price/)).toBeVisible();
    expect(screen.getByText(/Total value · uses an old price/)).toBeVisible();
    expect(screen.getByText(/RELIANCE 15m turned on/)).toBeInTheDocument();
    for (const change of [api.switchAll, api.switchSetup, api.sellNow, api.startMoney])
      expect(change).not.toHaveBeenCalled();
    fireEvent.click(card().getByRole("button", { name: "Show chart" }));
    expect(screen.getByText("Chart of RELIANCE")).toBeVisible();
  });

  it("switches everything or one setup", async () => {
    open();
    const all = await screen.findByRole("switch", { name: "Paper Trading" });
    fireEvent.click(all);
    await waitFor(() => expect(api.switchAll).toHaveBeenCalledWith(false));
    await waitFor(() => expect(all).toBeEnabled());
    fireEvent.click(
      screen.getByRole("switch", { name: "Paper Trading for RELIANCE 15m" }),
    );
    await waitFor(() => expect(api.switchSetup).toHaveBeenCalledWith("one", false));
  });

  it("asks before Sell now", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    open();
    await screen.findByRole("group", { name: "RELIANCE 15m" });
    fireEvent.click(card().getByRole("button", { name: "Sell now" }));
    expect(api.sellNow).not.toHaveBeenCalled();
    confirm.mockReturnValue(true);
    fireEvent.click(card().getByRole("button", { name: "Sell now" }));
    await waitFor(() => expect(api.sellNow).toHaveBeenCalledTimes(1));
  });

  it("asks for the starting money once, with a confirmation", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    api.view.mockResolvedValue({ ...view, account: { opened: false, problem: "" } });
    open();
    fireEvent.change(await screen.findByLabelText("Starting virtual money (₹)"), {
      target: { value: "100000" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Set starting money" }));
    await waitFor(() => expect(api.startMoney).toHaveBeenCalledWith(100000));
  });

  it("says why a change was refused and links to Diagnostics", async () => {
    api.switchSetup.mockRejectedValue(
      new ApiRequestError(409, "activity_conflict", "Choose a current named setup."),
    );
    open();
    fireEvent.click(
      await screen.findByRole("switch", { name: "Paper Trading for RELIANCE 15m" }),
    );
    expect(await screen.findByText(/Choose a current named setup/)).toBeVisible();
    expect(screen.getAllByRole("link", { name: "Open Diagnostics" })[0]).toBeVisible();
  });

  it.each([true, false])("allows no change while locked (%s) or unreachable", async (locked) => {
    if (!locked) api.view.mockRejectedValue(new Error("Unable to reach Kanasu."));
    open(locked);
    if (locked) {
      expect(await screen.findByRole("switch", { name: "Paper Trading" })).toBeDisabled();
      expect(card().getByRole("button", { name: "Sell now" })).toBeDisabled();
    } else {
      expect(await screen.findByRole("alert")).toHaveTextContent("Unable to reach Kanasu.");
      expect(screen.queryByRole("switch")).toBeNull();
    }
  });
});
