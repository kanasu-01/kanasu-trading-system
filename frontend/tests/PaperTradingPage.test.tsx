import {
  fireEvent,
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/apiClient";
import {
  paperApi,
  practiceApi,
  type PaperPractice,
  type PaperSetup,
  type PaperView,
  type SetupChart,
} from "@/api/paperViewApi";
import { PaperTradingPage } from "@/pages/PaperTradingPage";

vi.mock("@/api/paperViewApi", () => ({
  paperApi: {
    view: vi.fn(),
    startMoney: vi.fn(),
    switchAll: vi.fn(),
    switchSetup: vi.fn(),
    sellNow: vi.fn(),
    chart: vi.fn(),
    stockLimit: vi.fn(),
  },
  practiceApi: { view: vi.fn(), command: vi.fn(), chart: vi.fn() },
}));
// The drawing itself is tested in TradeChart.test.tsx.
vi.mock("@/components/ChartViews", () => ({
  TradeChart: ({
    data,
    onNeedEarlier,
  }: {
    data: SetupChart;
    onNeedEarlier?: () => void;
  }) => (
    <p onDoubleClick={onNeedEarlier}>
      Chart of {data.candles.length} candles
      {data.trades.map(
        (trade) =>
          ` · Buy ${trade.buy_price}` +
          (trade.sell_price === null ? "" : ` Sell ${trade.sell_price}`),
      )}
    </p>
  ),
}));
vi.mock("@/app/AppLayout", () => ({
  AppLayout: ({
    children,
    header,
  }: {
    children: React.ReactNode;
    header?: { end?: React.ReactNode };
  }) => (
    <>
      {header?.end}
      {children}
    </>
  ),
}));

const api = vi.mocked(paperApi);
const rehearsal = vi.mocked(practiceApi);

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
      items: [
        { at: "2026-01-06T09:00:00+05:30", text: "RELIANCE 15m turned on." },
      ],
    },
  ],
  assumptions: ["Profit is before fees."],
};

function open(part = "", locked = false) {
  render(
    <MemoryRouter initialEntries={["/paper" + part]}>
      <PaperTradingPage locked={locked} />
    </MemoryRouter>,
  );
}

const card = () => within(screen.getByRole("group", { name: "RELIANCE 15m" }));

/** Open the section menu from the part now shown, and choose another. */
function choose(current: string, next: string) {
  fireEvent.click(screen.getByRole("button", { name: current + " ▾" }));
  fireEvent.click(
    within(
      screen.getByRole("navigation", { name: "Paper sections" }),
    ).getByRole("button", { name: next }),
  );
}

const practice: PaperPractice = {
  state: "ready",
  speed: 1,
  speeds: [1, 4],
  money: 100000,
  setup: null,
  date: null,
  run: 0,
  setups: [
    {
      id: "one",
      name: "RELIANCE 15m",
      symbol: "RELIANCE",
      candle: "15m",
      instrument: "NSE-EQ-RELIANCE",
      first: "2026-01-05",
      last: "2026-01-07",
    },
    {
      id: "two",
      name: "INFY 5m",
      symbol: "INFY",
      candle: "5m",
      instrument: "NSE-EQ-INFY",
      first: "2026-02-02",
      last: "2026-02-03",
    },
  ],
};

const trade = {
  id: "t1",
  setup: "one",
  setup_name: "RELIANCE 15m",
  symbol: "RELIANCE",
  quantity: 3,
  bought_at: "2026-01-06T09:30:00+05:30",
  buy_price: 100,
  sold_at: "2026-01-06T10:00:00+05:30",
  sell_price: 105,
  profit: 15,
};

const candle = (start: string, end: string, close: number) => ({
  start: `2026-01-06T${start}:00+05:30`,
  end: `2026-01-06T${end}:00+05:30`,
  open: close,
  high: close,
  low: close,
  close,
  volume: 1000,
  forming: false,
  stop: null,
  target: null,
});

/** Bought in the second candle at 100 and sold in the third at 105. */
const chart: SetupChart = {
  setup: "one",
  message: "",
  candles: [
    candle("09:15", "09:30", 99),
    candle("09:30", "09:45", 102),
    candle("09:45", "10:15", 106),
  ],
  lines: [{ name: "SMA 9", pane: "price", values: [98, 100, 103] }],
  trades: [trade],
};

/** Practice with a day under way. */
const under = (state: PaperPractice["state"], change = {}): PaperView => ({
  ...view,
  trades: [trade, { ...trade, id: "t2", setup: "two", buy_price: 7 }],
  practice: {
    ...practice,
    setup: "one",
    date: "2026-01-06",
    run: 1,
    state,
    ...change,
  },
});

beforeEach(() => {
  vi.restoreAllMocks();
  api.view.mockReset().mockResolvedValue(view);
  api.switchAll.mockReset().mockResolvedValue({ ...view, on: false });
  api.switchSetup.mockReset().mockResolvedValue(view);
  api.sellNow.mockReset().mockResolvedValue(view);
  api.startMoney.mockReset().mockResolvedValue(view);
  api.stockLimit.mockReset().mockResolvedValue(view);
  api.chart.mockReset().mockResolvedValue(chart);
  rehearsal.chart.mockReset().mockResolvedValue(chart);
  rehearsal.view.mockReset().mockResolvedValue({ ...view, practice });
  rehearsal.command.mockReset().mockResolvedValue({ ...view, practice });
});

describe("Paper Trading screen", () => {
  it("shows each setup, marks old prices and changes nothing by being opened", async () => {
    open();
    await screen.findByRole("group", { name: "RELIANCE 15m" });
    expect(
      screen.getByText(/Simulated · Before fees · No real order/),
    ).toBeVisible();
    expect(card().getByText(/No stop-loss/)).toBeVisible();
    expect(card().getByText(/Old price/)).toBeVisible();
    expect(screen.getByText(/Total value · uses an old price/)).toBeVisible();
    for (const change of [
      api.switchAll,
      api.switchSetup,
      api.sellNow,
      api.startMoney,
    ])
      expect(change).not.toHaveBeenCalled();
    fireEvent.click(card().getByRole("button", { name: "Show chart" }));
    expect(await screen.findByText(/Chart of 3 candles/)).toBeVisible();
    expect(api.chart).toHaveBeenCalledWith("one");
    expect(rehearsal.view).not.toHaveBeenCalled();
  });

  it("puts the setup beside the heading and two rows of boxes below the chart", async () => {
    open("?section=chart");
    await screen.findByText(/Chart of 3 candles/);
    expect(screen.queryByText(/Simulated · Before fees/)).toBeNull();
    expect(screen.queryByText(/Paper Trading is on/)).toBeNull();
    expect(screen.queryByText(/Price chart ·/)).toBeNull();
    const all = within(screen.getByRole("group", { name: "All strategies" }));
    for (const label of [
      "Strategies running",
      "Open trades",
      "Profit trades today",
      "Loss trades today",
      "Today's P&L",
      "Total P&L",
    ])
      expect(all.getByText(label)).toBeVisible();
    expect(all.getAllByText(/^Before fees/)).toHaveLength(2);
    const one = within(screen.getByRole("group", { name: "This strategy" }));
    for (const label of ["Position", "Stop", "Target", "Strategy P&L"])
      expect(one.getByText(label)).toBeVisible();
    expect(one.getByText("Account value")).toBeVisible();
    expect(one.getByText(/^Before fees/)).toBeVisible();
    api.chart.mockClear();
    fireEvent.click(
      within(screen.getByRole("table", { name: "All setups" })).getByRole(
        "button",
        { name: "RELIANCE 15m" },
      ),
    );
    expect(screen.getByLabelText("Setup")).toHaveValue("one");
  });

  it("shows a setup with several stocks under its one switch", async () => {
    const stock = (symbol: string, holding: boolean) => ({
      key: `many~${symbol}`,
      instrument: symbol,
      symbol,
      status: holding ? ("Holding" as const) : ("Trading" as const),
      reason: "",
      price: 105,
      price_at: null,
      price_old: false,
      position: holding ? setup.position : null,
      profit: holding ? 15 : 0,
    });
    const many: PaperSetup = {
      ...setup,
      id: "many",
      name: "Fifty",
      symbol: "NIFTY 50",
      price: null,
      price_at: null,
      price_old: false,
      position: null,
      reason: "",
      held: 1,
      limit: 10,
      stocks: [stock("AAA", false), stock("BBB", true)],
    };
    api.view.mockResolvedValue({ ...view, setups: [many] });
    api.stockLimit.mockResolvedValue({ ...view, setups: [many] });
    open("?section=controls");
    const limit = await screen.findByLabelText(
      "Most stocks held at once for Fifty",
    );
    expect(limit).toHaveValue(10);
    fireEvent.change(limit, { target: { value: "4" } });
    fireEvent.click(screen.getByRole("button", { name: "Save limit" }));
    await waitFor(() => expect(api.stockLimit).toHaveBeenCalledWith("many", 4));
    fireEvent.click(screen.getByText("2 stocks · holding 1"));
    fireEvent.click(screen.getByRole("button", { name: "AAA", hidden: true }));
    await screen.findByText(/Chart of 3 candles/);
    expect(api.chart).toHaveBeenLastCalledWith("many", undefined, "AAA");
    fireEvent.change(screen.getByLabelText("Stock"), {
      target: { value: "BBB" },
    });
    await waitFor(() =>
      expect(api.chart).toHaveBeenLastCalledWith("many", undefined, "BBB"),
    );
  });

  it("shows one part at a time from the section menu", async () => {
    open();
    await screen.findByRole("group", { name: "RELIANCE 15m" });
    fireEvent.click(screen.getByRole("button", { name: "Overview ▾" }));
    const menu = screen.getByRole("navigation", { name: "Paper sections" });
    expect(
      within(menu)
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual([
      "Controls",
      "Overview",
      "Price Chart",
      "Orders",
      "Trades",
      "Daily List",
      "Assumptions",
      "Practice",
    ]);
    fireEvent.click(within(menu).getByRole("button", { name: "Orders" }));
    expect(screen.getByText("No Paper orders yet.")).toBeVisible();
    expect(screen.queryByRole("group", { name: "RELIANCE 15m" })).toBeNull();
    choose("Orders", "Daily List");
    expect(screen.getByText(/RELIANCE 15m turned on/)).toBeInTheDocument();
    expect(screen.queryByText("No Paper orders yet.")).toBeNull();
  });

  it("opens on the switches when Paper Trading is off, and stays there", async () => {
    api.view.mockResolvedValue({ ...view, on: false });
    api.switchAll.mockResolvedValue(view);
    open();
    fireEvent.click(
      await screen.findByRole("switch", { name: "Paper Trading" }),
    );
    await screen.findByText("Paper Trading is on.");
    expect(screen.getByRole("button", { name: "Controls ▾" })).toBeVisible();
  });

  it("switches everything or one setup", async () => {
    open("?section=controls");
    const all = await screen.findByRole("switch", { name: "Paper Trading" });
    fireEvent.click(all);
    await waitFor(() => expect(api.switchAll).toHaveBeenCalledWith(false));
    await waitFor(() => expect(all).toBeEnabled());
    fireEvent.click(
      screen.getByRole("switch", { name: "Paper Trading for RELIANCE 15m" }),
    );
    await waitFor(() =>
      expect(api.switchSetup).toHaveBeenCalledWith("one", false),
    );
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
    api.view.mockResolvedValue({
      ...view,
      account: { opened: false, problem: "" },
    });
    open();
    fireEvent.change(
      await screen.findByLabelText("Starting virtual money (₹)"),
      {
        target: { value: "100000" },
      },
    );
    fireEvent.click(screen.getByRole("button", { name: "Set starting money" }));
    await waitFor(() => expect(api.startMoney).toHaveBeenCalledWith(100000));
  });

  it("says why a change was refused and links to Diagnostics", async () => {
    api.switchSetup.mockRejectedValue(
      new ApiRequestError(
        409,
        "activity_conflict",
        "Choose a current named setup.",
      ),
    );
    open("?section=controls");
    fireEvent.click(
      await screen.findByRole("switch", {
        name: "Paper Trading for RELIANCE 15m",
      }),
    );
    expect(
      await screen.findByText(/Choose a current named setup/),
    ).toBeVisible();
    expect(
      screen.getAllByRole("link", { name: "Open Diagnostics" })[0],
    ).toBeVisible();
  });

  it("allows no change while locked", async () => {
    open("?section=controls", true);
    expect(
      await screen.findByRole("switch", { name: "Paper Trading" }),
    ).toBeDisabled();
    choose("Controls", "Overview");
    expect(card().getByRole("button", { name: "Sell now" })).toBeDisabled();
  });

  it("allows no change while unreachable", async () => {
    api.view.mockRejectedValue(new Error("Unable to reach Kanasu."));
    open();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Unable to reach Kanasu.",
    );
    expect(screen.queryByRole("switch")).toBeNull();
  });

  it("shows the chosen setup live, with no way to pause or move it", async () => {
    open("?section=chart");
    expect(
      await screen.findByText("Chart of 3 candles · Buy 100 Sell 105"),
    ).toBeVisible();
    for (const name of ["Play", "Pause", "Previous candle", "Next candle"])
      expect(screen.queryByRole("button", { name })).toBeNull();
    expect(screen.queryByLabelText("Speed")).toBeNull();
    expect(rehearsal.chart).not.toHaveBeenCalled();
  });

  it("asks for 250 more candles when the chart is scrolled back", async () => {
    api.chart.mockImplementation(async (_, back = 0) => ({
      ...chart,
      back,
      more: back < 500,
    }));
    open("?section=chart");
    const shown = await screen.findByText(/Chart of 3 candles/);
    fireEvent.doubleClick(shown);
    await waitFor(() => expect(api.chart).toHaveBeenLastCalledWith("one", 250));
    await waitFor(() => {
      fireEvent.doubleClick(screen.getByText(/Chart of 3 candles/));
      expect(api.chart).toHaveBeenLastCalledWith("one", 500);
    });
    fireEvent.doubleClick(screen.getByText(/Chart of 3 candles/));
    expect(api.chart).not.toHaveBeenCalledWith("one", 750);
  });

  it("says why there is no chart, or that Kanasu needs a restart", async () => {
    api.chart.mockResolvedValue({
      ...chart,
      message: "Switch this setup on in Controls to see its live chart.",
      candles: [],
    });
    open("?section=chart");
    expect(
      await screen.findByText(/Switch this setup on in Controls/),
    ).toBeVisible();
    expect(screen.queryByText(/Chart of/)).toBeNull();

    api.chart.mockRejectedValue(
      new ApiRequestError(404, "not_found", "Not Found"),
    );
    cleanup();
    open("?section=chart");
    expect(
      await screen.findByText("Restart Kanasu to see this chart."),
    ).toBeVisible();
  });

  it("opens Practice as one screen and starts one setup", async () => {
    open();
    await screen.findByRole("group", { name: "RELIANCE 15m" });
    choose("Overview", "Practice");
    expect(
      await screen.findByRole("heading", { name: "Paper Trading · Practice" }),
    ).toBeVisible();
    const date = await screen.findByLabelText("Date");
    expect(date).toHaveValue("2026-01-07");
    fireEvent.change(screen.getByLabelText("Setup"), {
      target: { value: "two" },
    });
    expect(date).toHaveValue("2026-02-03");
    expect(screen.queryByRole("switch")).toBeNull();
    expect(screen.queryByRole("button", { name: "Next candle" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Start practice" }));
    await waitFor(() =>
      expect(rehearsal.command).toHaveBeenCalledWith({
        action: "start",
        setup: "two",
        date: "2026-02-03",
        speed: 1,
        money: 100000,
      }),
    );
    for (const real of [
      api.switchAll,
      api.switchSetup,
      api.sellNow,
      api.startMoney,
    ])
      expect(real).not.toHaveBeenCalled();
  });

  const profit = () =>
    screen.getByText("Practice profit").parentElement!.textContent;
  const press = (name: string) =>
    fireEvent.click(screen.getByRole("button", { name }));

  it("shows the practice chart, profit, trades and controls", async () => {
    rehearsal.view.mockResolvedValue(under("playing"));
    rehearsal.command.mockResolvedValue(under("paused"));
    open("?mode=practice");
    expect(
      await screen.findByText("Chart of 3 candles · Buy 100 Sell 105"),
    ).toBeVisible();
    expect(rehearsal.chart).toHaveBeenCalledWith("one");
    expect(profit()).toContain("15.00");
    expect(
      screen.getByRole("table", { name: "Practice trades" }),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "Start practice" })).toBeNull();
    expect(screen.getByRole("button", { name: "Play" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Speed"), {
      target: { value: "4" },
    });
    await waitFor(() =>
      expect(rehearsal.command).toHaveBeenCalledWith({
        action: "continue",
        speed: 4,
      }),
    );
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Play" })).toBeEnabled(),
    );
    press("Next candle");
    await waitFor(() =>
      expect(rehearsal.command).toHaveBeenCalledWith({
        action: "next",
        speed: 4,
      }),
    );
  });

  it("goes back candle by candle and shows things as they were", async () => {
    rehearsal.view.mockResolvedValue(under("paused"));
    open("?mode=practice");
    await screen.findByText("Chart of 3 candles · Buy 100 Sell 105");

    press("Previous candle"); // the sale had not happened yet
    expect(screen.getByText("Chart of 2 candles · Buy 100")).toBeVisible();
    expect(screen.getByText(/Looking back at/)).toBeVisible();
    expect(profit()).toContain("6.00"); // 3 shares, 100 to 102
    expect(
      within(
        screen.getByRole("table", { name: "Practice trades" }),
      ).getAllByText("Open").length,
    ).toBe(2);

    press("Previous candle"); // nothing had been bought
    expect(screen.getByText("Chart of 1 candles")).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Previous candle" }),
    ).toBeDisabled();

    press("Next candle");
    press("Next candle"); // back at the newest candle
    expect(
      screen.getByText("Chart of 3 candles · Buy 100 Sell 105"),
    ).toBeVisible();
    expect(screen.queryByText(/Looking back at/)).toBeNull();
    expect(rehearsal.command).not.toHaveBeenCalled(); // looking changes nothing
  });

  it("plays forward again after going back, then carries on", async () => {
    // At speed 1 a candle takes longer than the gap between two chart readings.
    rehearsal.view.mockResolvedValue(under("paused"));
    rehearsal.command.mockResolvedValue(under("playing"));
    // Each reading is a new object, as from the server.
    rehearsal.chart.mockImplementation(async () => structuredClone(chart));
    open("?mode=practice");
    await screen.findByText("Chart of 3 candles · Buy 100 Sell 105");
    press("Previous candle");
    press("Previous candle");
    press("Play");
    expect(screen.getByRole("button", { name: "Pause" })).toBeEnabled();
    await waitFor(
      () =>
        expect(rehearsal.command).toHaveBeenCalledWith({
          action: "continue",
          speed: 1,
        }),
      { timeout: 4000 },
    );
    expect(
      screen.getByText("Chart of 3 candles · Buy 100 Sell 105"),
    ).toBeVisible();
  });

  it("restarts from zero only after it is confirmed", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    rehearsal.view.mockResolvedValue(under("stopped"));
    open("?mode=practice");
    await screen.findByText(/Chart of 3 candles/);
    expect(screen.getByRole("button", { name: "Next candle" })).toBeDisabled();
    press("Restart");
    expect(rehearsal.command).not.toHaveBeenCalled();
    confirm.mockReturnValue(true);
    press("Restart");
    await waitFor(() =>
      expect(rehearsal.command).toHaveBeenCalledWith({
        action: "start",
        setup: "one",
        date: "2026-01-06",
        speed: 1,
        money: 100000,
      }),
    );
  });
});
