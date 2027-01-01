import { useEffect, useRef, useState } from "react";
import { apiRequest } from "@/api/apiClient";
import { gain, marketTime } from "@/lib/display";
import type { SavedBacktestOption } from "@/types/backtest";
import type { Heading } from "./runs";

export type Summary = {
  strategy: string | null;
  first: string | null;
  last: string | null;
  trades: number | null;
  drawdown_pct: number | null;
  profit: number | null;
  before_fees: boolean | null;
  incomplete_candles: boolean | null;
};
export type Row = SavedBacktestOption & {
  summary: Summary | null;
  failed?: boolean;
  /** A run of several stocks (with its members), or one of its stocks' results. */
  group?: { name: string; run: Heading; members?: Row[] };
};

const address = "/backtest/result-rows";
const refreshEvery = 15_000;

/** Every saved result, newest first. Missing figures are filled one at a time. */
export function useResultRows(paused: boolean) {
  const [rows, set] = useState<Row[]>();
  const [error, fail] = useState("");
  const [tick, refresh] = useState(0);
  const busy = useRef(false);
  const tried = useRef(new Map<string, number>());

  useEffect(() => {
    let current = true;
    apiRequest<Row[]>(address, undefined, "Saved Backtests are unavailable.").then(
      (items) => {
        if (!current) return;
        fail("");
        set((before) =>
          (Array.isArray(items) ? items : [])
            .filter((item) => item.evidence_id)
            .map((item) => {
              const known = before?.find((r) => r.evidence_id === item.evidence_id);
              return item.summary || !known ? item : { ...item, summary: known.summary, failed: known.failed };
            }),
        );
      },
      (e: Error) => {
        if (current) fail(e.message);
      },
    );
    return () => {
      current = false;
    };
  }, [tick]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") refresh((n) => n + 1);
    }, refreshEvery);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const next = rows?.find((r) => !r.summary && !r.failed);
    if (paused || !next || busy.current) return;
    busy.current = true;
    const attempt = (tried.current.get(next.evidence_id) ?? 0) + 1;
    tried.current.set(next.evidence_id, attempt);
    const fill = (change: Partial<Row>) => {
      busy.current = false;
      set((before) =>
        before?.map((r) => (r.evidence_id === next.evidence_id ? { ...r, ...change } : r)),
      );
    };
    apiRequest<Summary>(
      address + "/" + encodeURIComponent(next.evidence_id),
      { signal: AbortSignal.timeout(120_000) },
      "Saved result figures are unavailable.",
    ).then(
      (summary) => fill({ summary }),
      // One more try covers a passing clash or a busy server.
      () => fill({ failed: attempt > 1 }),
    );
  }, [rows, paused]);

  return { rows, error, reload: () => refresh((n) => n + 1) };
}

export const title = (row: Row) =>
  (row.group ? [row.group.name, row.symbol] : [row.summary?.strategy, row.symbol, row.timeframe])
    .filter(Boolean)
    .join(" · ");

const day = (value: string, year?: boolean) =>
  new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: year ? "numeric" : undefined,
    timeZone: "UTC",
  }).format(new Date(value + "T00:00:00Z"));

const missing = (row: Row) =>
  row.failed ? "Cannot verify" : row.summary ? "Not recorded" : "Loading…";

export function tested(row: Row) {
  const { first, last } = row.summary ?? {};
  if (!first || !last) return missing(row);
  return day(first, first.slice(0, 4) !== last.slice(0, 4)) + " to " + day(last, true);
}
export const runAt = (row: Row) => marketTime(row.created_at);
export function profit(row: Row) {
  const members = row.group?.members;
  if (members) {
    if (!members.length) return "No result";
    if (!members.every((m) => m.summary || m.failed)) return "Loading…";
    return `${members.filter((m) => (m.summary?.profit ?? 0) > 0).length} of ${members.length} in profit`;
  }
  return row.summary?.profit == null
    ? missing(row)
    : gain(row.summary.profit) + (row.summary.before_fees ? " before fees" : " after fees");
}
export const count = (row: Row) =>
  row.summary?.trades ?? (row.group?.members && !row.failed ? "Loading…" : missing(row));
export const drawdown = (row: Row) =>
  row.group?.members
    ? "Per stock"
    : row.summary?.drawdown_pct == null
      ? missing(row)
      : row.summary.drawdown_pct.toFixed(2) + "%";

export function matches(row: Row, query: string) {
  // A run is also found by the name of any of its stocks.
  const stocks = row.group?.members?.map((m) => m.symbol) ?? [];
  const text = [title(row), tested(row), runAt(row), row.evidence_id, ...stocks].join(" ").toLowerCase();
  return query.toLowerCase().split(/\s+/).every((word) => text.includes(word));
}

export type ListView = {
  query: string;
  strategy: string;
  sort: string;
  down: boolean;
  page: number;
};
export const firstView: ListView = { query: "", strategy: "", sort: "run", down: true, page: 0 };
