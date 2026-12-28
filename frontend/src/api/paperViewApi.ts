import { apiRequest } from "./apiClient";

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

export interface PaperView {
  now: string;
  on: boolean;
  account: PaperAccount;
  connection: string | null;
  setups: PaperSetup[];
  orders: {
    order: string;
    at: string;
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
    setup_name: string;
    symbol: string;
    quantity: number;
    bought_at: string | null;
    buy_price: number | null;
    sold_at: string | null;
    sell_price: number | null;
    profit: number | null;
  }[];
  days: { day: string; items: { at: string; text: string }[] }[];
  assumptions: string[];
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

export const paperApi = {
  view: () =>
    apiRequest<PaperView>(
      "/paper-trading/view",
      undefined,
      "Paper Trading could not be loaded.",
    ),
  startMoney: (amount: number) => send("/start-money", { amount }),
  switchAll: (on: boolean) => send("/switch", { on }),
  switchSetup: (id: string, on: boolean) =>
    send(`/setups/${encodeURIComponent(id)}/switch`, { on }),
  sellNow: (id: string) => send(`/setups/${encodeURIComponent(id)}/sell`),
};
