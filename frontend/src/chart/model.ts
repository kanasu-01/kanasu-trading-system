import { toUnixSeconds } from "./utils/time";
import { formatFillPrice } from "./utils/price";
import { apiRequest } from "@/api/apiClient";
import type { BacktestTrade } from "@/types/backtest";
import type { BarRecord } from "@/types/BarRecord";

export const intervals = ["1m", "3m", "5m", "10m", "15m", "30m", "1h", "1d"];
export const kinds = ["Candlestick", "Bar", "Line", "Area"] as const;
export const catalogue: Record<string, [string, number[], string[], string[]]> =
  {
    SMA: ["Simple Moving Average", [20], ["Periods"], ["SMA"]],
    EMA: ["Exponential Moving Average", [20], ["Periods"], ["EMA"]],
    Supertrend: [
      "Supertrend",
      [10, 3],
      ["Periods", "Multiplier"],
      ["Supertrend"],
    ],
    ADX: [
      "Average Directional Index / DMI",
      [14],
      ["Periods"],
      ["ADX", "+DI", "−DI"],
    ],
    RSI: ["Relative Strength Index", [14], ["Periods"], ["RSI"]],
    MACD: [
      "Moving Average Convergence Divergence",
      [12, 26, 9],
      ["Fast", "Slow", "Signal"],
      ["MACD", "Signal", "Histogram"],
    ],
    Stochastic: [
      "Stochastic Oscillator",
      [14, 3, 3],
      ["Periods", "Smooth K", "Smooth D"],
      ["%K", "%D"],
    ],
    Bollinger: [
      "Bollinger Bands",
      [20, 2],
      ["Periods", "Deviations"],
      ["Middle", "Upper", "Lower"],
    ],
    ATR: ["Average True Range", [14], ["Periods"], ["ATR"]],
    VWAP: ["Session Volume Weighted Average Price", [], [], ["Session VWAP"]],
    OBV: ["On-Balance Volume", [], [], ["OBV"]],
    "Volume MA": ["Volume Moving Average", [20], ["Periods"], ["Volume MA"]],
  };
export type Study = {
  name: string;
  params: number[];
  source: string;
  visible: boolean;
  color: string;
};
export type Style = {
  kind: (typeof kinds)[number];
  interval: string;
  studies: Study[];
  volume: boolean;
  oi: boolean;
  markers: boolean;
  signals: boolean;
  zones: boolean;
  fast: boolean;
  slow: boolean;
  sizes: number[];
};
export type Mode = "Replay" | "Market" | "Backtest" | "Paper";
export type Preferences = {
  defaults?: Style;
  views: Partial<Record<Mode, Style>>;
  templates: Record<string, Study[]>;
  instrument?: string;
};
export type Archive = {
  instrument: string;
  source: string;
  basis: string;
  first: string;
  last: string;
  interval: string;
};
export type Point = {
  start: string;
  end: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number | null;
  interest: number | null;
  previousInterest?: number | null;
  state: string;
  breakBefore?: boolean;
  values: (number | null)[][];
  kind: string;
  revision?: number;
  acquisition?: string[];
  records?: BarRecord[];
};
export type Projection = {
  rows: Point[];
  more: boolean;
  detail: {
    quote?: {
      price: number;
      received: string;
      exchange_time: string;
      change: number | null;
      percent: number | null;
    };
    source: string;
    freshness?: string;
    phase?: string;
    gaps?: unknown[];
    disputed?: unknown[];
    pending?: unknown[];
    from_date?: string;
    to_date?: string;
  };
};
export const standard = (interval = "1m"): Style => ({
  kind: "Candlestick",
  interval,
  studies: [],
  volume: false,
  oi: false,
  markers: true,
  signals: true,
  zones: true,
  fast: true,
  slow: true,
  sizes: [],
});
export const fmt = (v?: number | null) =>
  v == null ? "N/A" : formatFillPrice(v);
export const title = (s: Study) =>
  [s.name, s.params.join("/"), s.source !== "close" ? s.source : ""]
    .filter(Boolean)
    .join(" ");
export function send<T>(path: string, data: unknown, signal?: AbortSignal) {
  return apiRequest<T>(
    path,
    {
      method: path.startsWith("/inputs") ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
      signal,
    },
    "Check chart selection, permissions and history.",
  );
}

export function summary(rows: Point[], a: number, b: number) {
  const selection = rows.slice(a, b + 1),
    first = selection[0],
    last = selection.at(-1)!;
  const incomplete = selection.some(
    (r, i) => r.state === "Incomplete" || (i > 0 && r.breakBefore),
  );
  const high = Math.max(...selection.map((r) => r.high)),
    low = Math.min(...selection.map((r) => r.low));
  const delta =
    first.state === "Incomplete" || last.state === "Incomplete"
      ? null
      : last.close - first.open;
  const oi = selection
    .slice()
    .reverse()
    .find((r) => r.interest != null);
  const before = rows[a - 1];
  const basis = before
    ? before.state === "Complete"
      ? before.interest
      : null
    : first.previousInterest;
  const oiChange =
    !incomplete && !first.breakBefore && basis != null && last.interest != null
      ? last.interest - basis
      : null;
  return {
    incomplete,
    provisional: last.state === "Forming",
    open: first.open,
    close: last.close,
    high,
    low,
    range: high - low,
    delta,
    percent: first.open && delta != null ? (100 * delta) / first.open : null,
    volume:
      incomplete || selection.some((r) => r.volume == null)
        ? null
        : selection.reduce((v, r) => v + r.volume!, 0),
    oi,
    oiChange,
  };
}

export function withEvidence(rows: Point[], records: BarRecord[]) {
  let i = 0;
  return rows.map((row) => {
    const events = [];
    while (
      i < records.length &&
      toUnixSeconds(records[i].timestamp) * 1000 < Date.parse(row.end)
    ) {
      if (toUnixSeconds(records[i].timestamp) * 1000 >= Date.parse(row.start))
        events.push(records[i]);
      i++;
    }
    return { ...row, records: events };
  });
}

// The Replay controller has already authenticated and revealed this prefix.
// For the native interval no new market query or calculation is required.
export function nativeReplay(
  records: BarRecord[],
  cursor: number,
  interval: string,
  limit: number,
): Point[] {
  const step =
    parseInt(interval) *
    (interval.endsWith("d") ? 86400 : interval.endsWith("h") ? 3600 : 60);
  const start = Math.max(0, cursor + 1 - limit);
  return records.slice(start, cursor + 1).map((r, i) => {
    const stamp = toUnixSeconds(r.timestamp);
    return {
      start: r.timestamp,
      end: new Date((stamp + step) * 1000).toISOString(),
      open: r.open,
      high: r.high,
      low: r.low,
      close: r.close,
      volume: r.volume,
      interest: null,
      state: "Complete",
      kind: "Recorded",
      records: [r],
      values: [],
      breakBefore:
        i > 0 && stamp - toUnixSeconds(records[start + i - 1].timestamp) > step,
    };
  });
}

// Only completed recorded trades are eligible for historical annotations.
export function annotate(records: BarRecord[], trades: BacktestTrade[]) {
  const closed = new Map(
    trades.map((t) => [t.symbol + "|" + toUnixSeconds(t.exit_time), t]),
  );
  return records.map((r) => ({
    ...r,
    executions: r.executions?.map((f) => {
      const t = closed.get(f.symbol + "|" + toUnixSeconds(f.timestamp));
      return t && f.net_pnl != null
        ? { ...f, reason: t.exit_reason, stop_price: t.stop_price }
        : f;
    }),
  }));
}
