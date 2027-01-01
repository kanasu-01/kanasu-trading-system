import { apiRequest } from "./apiClient";

/** One stock of a setup that has several. */
export type PaperStock = Pick<
  PaperSetup,
  | "instrument"
  | "symbol"
  | "status"
  | "reason"
  | "price"
  | "price_at"
  | "price_old"
  | "position"
  | "profit"
> & { key: string };

export interface PaperSetup {
  id: string;
  strategy_name: string;
  name: string;
  instrument: string;
  symbol: string;
  interval: string;
  candle: string;
  stoploss: boolean;
  intraday: boolean;
  on: boolean;
  selling: boolean;
  status: "Off" | "Holding" | "Waiting to buy" | "Trading" | "Not traded";
  reason: string;
  price: number | null;
  price_at: string | null;
  price_old: boolean;
  position: {
    quantity: number;
    entry_price: number;
    entry_time: string | null;
    stop: number | null;
    target: number | null;
  } | null;
  profit: number;
  /** How many of its stocks hold shares now. */
  held?: number;
  /** The most stocks it may hold at once, when it has several. */
  limit?: number | null;
  stocks?: PaperStock[];
  /** The stock being looked at on the chart. */
  key?: string;
}

export type PaperAccount =
  | { opened: false; problem: string }
  | {
      opened: true;
      problem: string;
      starting: number;
      cash: number;
      unsettled: number;
      reserved: number;
      available: number;
      total: number;
      today: number;
      old: boolean;
    };

export interface PaperPractice {
  state: "ready" | "playing" | "paused" | "stopped" | "finished";
  speed: number;
  speeds: number[];
  money: number;
  setup: string | null;
  date: string | null;
  run: number;
  setups: {
    id: string;
    name: string;
    symbol: string;
    candle: string;
    instrument: string;
    first: string | null;
    last: string | null;
  }[];
}

export interface PracticeCommand {
  action: "start" | "pause" | "continue" | "next" | "stop";
  setup?: string;
  date?: string;
  speed?: number;
  money?: number;
}

export interface PaperView {
  practice?: PaperPractice;
  now: string;
  on: boolean;
  account: PaperAccount;
  connection: string | null;
  setups: PaperSetup[];
  orders: {
    order: string;
    at: string;
    setup?: string;
    setup_name: string;
    symbol: string;
    side: string;
    purpose: string;
    kind: string;
    status: string;
    reason: string;
    quantity: number | null;
    price: number | null;
    limit: number | null;
    trigger: number | null;
  }[];
  trades: {
    id: string;
    setup: string;
    setup_name: string;
    symbol: string;
    quantity: number;
    bought_at: string | null;
    buy_price: number | null;
    sold_at: string | null;
    sell_price: number | null;
    profit: number | null;
    /** Why it was sold: signal, stop-loss, target, session exit or another rule. */
    reason?: string | null;
  }[];
  days: { day: string; items: { at: string; text: string }[] }[];
  assumptions: string[];
}

export interface ChartCandle {
  start: string;
  end: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number | null;
  /** The candle still being built from live prices. */
  forming: boolean;
  stop: number | null;
  target: number | null;
}

export type ChartTrade = PaperView["trades"][number];

export interface SetupChart {
  setup: string;
  /** Why there is nothing to draw, or empty. */
  message: string;
  /** How many earlier candles this answer was asked for. */
  back?: number;
  /** Whether there may be still earlier candles to load. */
  more?: boolean;
  candles: ChartCandle[];
  /** What the setup's rules read: one value, or none, for each candle. */
  lines: { name: string; pane: string; values: (number | null)[] }[];
  trades: ChartTrade[];
  /** Orders that were refused, to mark on the chart. */
  rejected?: { at: string; side: string; reason: string }[];
}

const failed = "Paper Trading could not be updated. Check its current state.";

function send(path: string, body?: unknown) {
  return apiRequest<PaperView>(
    "/paper-trading" + path,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    },
    failed,
  );
}

const load = (path: string) =>
  apiRequest<PaperView>(
    "/paper-trading" + path,
    undefined,
    "Paper Trading could not be loaded.",
  );

const draw = (path: string, setup: string, back: number, stock = "") =>
  apiRequest<SetupChart>(
    `/paper-trading${path}?setup=${encodeURIComponent(setup)}` +
      (back ? `&back=${back}` : "") +
      (stock ? `&stock=${encodeURIComponent(stock)}` : ""),
    undefined,
    "The chart could not be loaded.",
  );

export const paperApi = {
  view: () => load("/view"),
  chart: (setup: string, back = 0, stock = "") =>
    draw("/chart", setup, back, stock),
  stockLimit: (id: string, stocks: number) =>
    send(`/setups/${encodeURIComponent(id)}/limit`, { stocks }),
  switchAll: (on: boolean) => send("/switch", { on }),
  switchSetup: (id: string, on: boolean) =>
    send(`/setups/${encodeURIComponent(id)}/switch`, { on }),
  sellNow: (id: string) => send(`/setups/${encodeURIComponent(id)}/sell`),
  startMoney: (amount: number) => send("/start-money", { amount }),
};

// Practice has its own addresses and its own records.
export const practiceApi = {
  view: () => load("/practice/view"),
  chart: (setup: string, back = 0) => draw("/practice/chart", setup, back),
  command: (command: PracticeCommand) => send("/practice", command),
};
