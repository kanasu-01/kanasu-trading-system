import { useEffect, useMemo, useState } from "react";
import { apiRequest } from "@/api/apiClient";
import type { Row } from "./results";

/** One Start over several stocks (M9.8.13 point 2.11, M10 point 2.5). */
export type Heading = {
  id: string;
  name: string;
  stock_list: string | null;
  list_date: string | null;
  first: string;
  last: string;
  started: string;
  stocks: number;
  finished: number;
  done: number;
  waiting: number;
  failed: number;
  stopped: number;
  /** The saved results of the run's stocks. */
  results: string[];
};

export const runKey = (id: string) => "run:" + id;
export const runOf = (key: string) => (key.startsWith("run:") ? key.slice(4) : "");

export const counts = (run: Heading) =>
  `${run.stocks} stocks · ${run.done} done · ${run.waiting} waiting · ${run.failed} failed` +
  (run.stopped ? ` · ${run.stopped} stopped` : "");

/** One entry for each run in place of its stocks' results; other results stay as they are. */
export function group(rows: Row[], runs: Heading[]) {
  const saved = new Map(rows.map((row) => [row.evidence_id, row]));
  const member = new Map<string, Row>();
  const entries: Row[] = runs.map((run) => {
    const members = run.results.flatMap((id) => {
      const row = saved.get(id);
      return row ? [row] : [];
    });
    for (const row of members) member.set(row.evidence_id, { ...row, group: { name: run.name, run } });
    const read = members.every((row) => row.summary);
    return {
      evidence_id: runKey(run.id),
      created_at: run.started,
      symbol: "",
      timeframe: null,
      status: "completed",
      failed: members.some((row) => row.failed),
      group: { name: run.name, run, members },
      summary: {
        strategy: members.find((row) => row.summary?.strategy)?.summary?.strategy ?? null,
        first: run.first,
        last: run.last,
        trades: read ? members.reduce((sum, row) => sum + (row.summary!.trades ?? 0), 0) : null,
        drawdown_pct: null,
        profit: null,
        before_fees: true,
        incomplete_candles: members.some((row) => row.summary?.incomplete_candles),
      },
    };
  });
  entries.push(...rows.filter((row) => !member.has(row.evidence_id)));
  entries.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
  return { entries, member };
}

/** The saved results as the lists show them, with each run of several stocks as one entry. */
export function useRunEntries(rows: Row[] | undefined, walk: boolean) {
  const [runs, set] = useState<Heading[]>();
  const [tick, refresh] = useState(0);
  const address = walk ? "/walk-forward/runs" : "/backtesting/runs";

  useEffect(() => {
    let live = true;
    let timer = 0;
    const again = (delay: number) => {
      timer = window.setTimeout(() => {
        if (document.visibilityState === "visible") refresh((n) => n + 1);
        else again(delay);
      }, delay);
    };
    apiRequest<Heading[]>(address, undefined, "Runs with several stocks are unavailable.").then(
      (items) => {
        if (!live) return;
        const list = (Array.isArray(items) ? items : []).filter((run) => Array.isArray(run?.results));
        set(list);
        again(list.some((run) => run.waiting) ? 4000 : 15_000);
      },
      () => {
        if (!live) return;
        set((before) => before ?? []);
        again(8000);
      },
    );
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [address, tick]);

  const { entries, member } = useMemo(() => group(rows ?? [], runs ?? []), [rows, runs]);
  return {
    runs: runs ?? [],
    ready: !!rows && !!runs,
    entries,
    member,
    reload: () => refresh((n) => n + 1),
  };
}
