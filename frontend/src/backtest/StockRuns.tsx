import { useEffect, useState } from "react";
import { apiRequest } from "@/api/apiClient";
import { download } from "@/lib/csv";
import { gain, marketTime, rate } from "@/lib/display";
import { counts, type Heading } from "./runs";

type Figures = {
  first: string | null;
  last: string | null;
  days: number;
  trades: number;
  won: number;
  lost: number;
  average_return_pct: number | null;
  profit: number;
  drawdown_pct: number;
  incomplete_candles: boolean;
  // Walk-Forward only.
  combined_return_pct?: number;
  efficiency_pct?: number | null;
  worst_part_drawdown_pct?: number;
  profitable_parts?: number;
  windows?: number;
};
type StockRow = {
  instrument: string;
  symbol: string;
  state: string;
  evidence: string | null;
  reason: string | null;
  figures: Figures | null;
};
type Run = Heading & {
  rows: StockRow[];
  totals: {
    tested: number;
    in_profit: number;
    trades: number;
    average_return_pct: number | null;
    median_return_pct: number | null;
    windows?: number;
    profitable_windows?: number;
  };
};

const plain = (n: number | null | undefined) => (n == null ? "" : n.toFixed(2));
type Column = {
  name: string;
  value: (row: StockRow) => string | number | null | undefined;
  show: (row: StockRow) => string;
};
const backtestColumns: Column[] = [
  { name: "Stock", value: (r) => r.symbol, show: (r) => r.symbol },
  {
    name: "Dates tested",
    value: (r) => r.figures?.first,
    show: (r) => `${r.figures!.first} to ${r.figures!.last}`,
  },
  { name: "Days checked", value: (r) => r.figures?.days, show: (r) => String(r.figures!.days) },
  { name: "Trades", value: (r) => r.figures?.trades, show: (r) => String(r.figures!.trades) },
  { name: "Won", value: (r) => r.figures?.won, show: (r) => String(r.figures!.won) },
  { name: "Lost", value: (r) => r.figures?.lost, show: (r) => String(r.figures!.lost) },
  {
    name: "Average return per trade",
    value: (r) => r.figures?.average_return_pct,
    show: (r) => rate(r.figures!.average_return_pct),
  },
  { name: "Profit before fees", value: (r) => r.figures?.profit, show: (r) => gain(r.figures!.profit) },
  { name: "Max drawdown", value: (r) => r.figures?.drawdown_pct, show: (r) => plain(r.figures!.drawdown_pct) + "%" },
];

const walkColumns: Column[] = [
  backtestColumns[0],
  backtestColumns[1],
  { name: "Out-of-sample return", value: (r) => r.figures?.combined_return_pct, show: (r) => rate(r.figures!.combined_return_pct) },
  {
    name: "Profitable windows",
    value: (r) => r.figures && r.figures.profitable_parts! / r.figures.windows!,
    show: (r) => `${r.figures!.profitable_parts} of ${r.figures!.windows}`,
  },
  {
    name: "Walk-Forward Efficiency",
    value: (r) => r.figures?.efficiency_pct,
    show: (r) => (r.figures!.efficiency_pct == null ? "Not available" : plain(r.figures!.efficiency_pct) + "%"),
  },
  {
    name: "Worst drawdown of one part",
    value: (r) => r.figures?.worst_part_drawdown_pct,
    show: (r) => plain(r.figures!.worst_part_drawdown_pct) + "%",
  },
  { name: "Trades", value: (r) => r.figures?.trades, show: (r) => String(r.figures!.trades) },
];

const waiting: Record<string, string> = {
  queued: "Waiting",
  preparing: "Getting candles",
  running: "Testing",
  finalizing: "Saving",
  stopping: "Stopping",
  cancelled: "Stopped",
};

function note(row: StockRow) {
  return row.reason || waiting[row.state] || "Not tested";
}

function save(run: Run, walk: boolean) {
  if (walk) {
    download(`${run.name} Walk-Forward ${run.first} to ${run.last}`, [
      ["Stock", "From", "To", "Out-of-sample return %", "Profitable windows", "Windows",
        "Walk-Forward Efficiency %", "Worst drawdown of one part %", "Trades", "Note"],
      ...run.rows.map((r) => [
        r.symbol, r.figures?.first ?? "", r.figures?.last ?? "",
        r.figures?.combined_return_pct ?? "", r.figures?.profitable_parts ?? "",
        r.figures?.windows ?? "", r.figures?.efficiency_pct ?? "",
        r.figures?.worst_part_drawdown_pct ?? "", r.figures?.trades ?? "",
        r.figures ? (r.figures.incomplete_candles ? "Incomplete candle coverage" : "") : note(r),
      ]),
    ]);
    return;
  }
  download(`${run.name} ${run.first} to ${run.last}`, [
    ["Stock", "From", "To", "Days checked", "Trades", "Won", "Lost",
      "Average return per trade %", "Profit before fees", "Max drawdown %", "Note"],
    ...run.rows.map((r) => [
      r.symbol, r.figures?.first ?? "", r.figures?.last ?? "", r.figures?.days ?? "",
      r.figures?.trades ?? "", r.figures?.won ?? "", r.figures?.lost ?? "",
      r.figures?.average_return_pct ?? "", r.figures?.profit ?? "", r.figures?.drawdown_pct ?? "",
      r.figures ? (r.figures.incomplete_candles ? "Incomplete candle coverage" : "") : note(r),
    ]),
  ]);
}

/** Every stock of one Start in one table (M9.8.13 points 2.7, 2.9 and 2.11, M10 points 2.4 and 2.5). */
export function StockRuns({
  selected,
  back,
  backLabel,
  open,
  walk = false,
}: {
  walk?: boolean;
  selected: string;
  back: () => void;
  backLabel: string;
  open: (evidence: string) => void;
}) {
  const [run, load] = useState<Run>();
  const [error, fail] = useState("");
  const [tick, refresh] = useState(0);
  const [order, sort] = useState({ index: -1, direction: 1 });
  const [stopping, stop] = useState(false);
  const current = run?.id === selected ? run : undefined;
  const working = !current || current.finished < current.stocks;
  const columns = walk ? walkColumns : backtestColumns;
  const address = walk ? "/walk-forward/runs" : "/backtesting/runs";

  useEffect(() => {
    let live = true;
    let timer = 0;
    apiRequest<Run>(
      `${address}/${selected}`,
      { signal: AbortSignal.timeout(120_000) },
      "The table of stocks is unavailable.",
    ).then(
      (value) => {
        if (!live) return;
        fail("");
        load(value);
        if (value.finished < value.stocks) timer = window.setTimeout(() => refresh((n) => n + 1), 4000);
      },
      (e: Error) => {
        if (!live) return;
        fail(e.message);
        timer = window.setTimeout(() => refresh((n) => n + 1), 8000);
      },
    );
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [address, selected, tick]);

  async function stopRest() {
    if (!window.confirm("Stop the remaining tests? Finished ones are kept.")) return;
    stop(true);
    try {
      await apiRequest(`/backtesting/runs/${selected}/stop`, { method: "POST" }, "The tests could not be stopped.");
      refresh((n) => n + 1);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      stop(false);
    }
  }

  const column = columns[order.index];
  const rows = current && column
    ? [...current.rows].sort((a, b) => {
        const x = column.value(a),
          y = column.value(b);
        if (x == null || y == null) return Number(x == null) - Number(y == null);
        return order.direction * (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y)));
      })
    : current?.rows;

  return (
    <section aria-label="Results for all stocks">
      <h2>Results for all stocks</h2>
      {current && (
        <p className="result-line">
          {current.name} · {current.first} to {current.last} · run {marketTime(current.started)}
        </p>
      )}
      <div className="past-filters">
        <button type="button" onClick={back}>‹ {backLabel}</button>
        {current && working && (
          <button type="button" disabled={stopping} onClick={stopRest}>{walk ? "Cancel" : "Stop"}</button>
        )}
        {current && <button type="button" onClick={() => save(current, walk)}>Download CSV</button>}
      </div>
      {error && <p role="alert">{error}</p>}
      {!current && !error && <p role="status">Opening the table…</p>}
      {current && (
        <>
          <p role="status">{counts(current)}</p>
          {current.stock_list && (
            <p>
              Today's {current.stock_list} list, so past results can look better than they were. List of {current.list_date}.
            </p>
          )}
          <p className="result-line">
            Stocks tested {current.totals.tested} · In profit {current.totals.in_profit} · Trades {current.totals.trades}
            {walk && ` · Profitable windows ${current.totals.profitable_windows} of ${current.totals.windows}`}
            {" · "}{walk ? "Average out-of-sample return" : "Average return per trade"} {rate(current.totals.average_return_pct)}
            {" · "}Median {rate(current.totals.median_return_pct)} · Simulated · Before fees
          </p>
          <div className="past-table">
            <table>
              <thead>
                <tr>
                  {columns.map((c, index) => (
                    <th
                      key={c.name}
                      aria-sort={order.index === index ? (order.direction > 0 ? "ascending" : "descending") : "none"}
                    >
                      <button
                        type="button"
                        onClick={() => sort({ index, direction: order.index === index ? -order.direction : index ? -1 : 1 })}
                      >
                        {c.name}
                        {order.index === index && (order.direction > 0 ? " ↑" : " ↓")}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows!.map((row) => (
                  <tr key={row.instrument}>
                    <td>
                      {row.evidence ? (
                        <button type="button" onClick={() => open(row.evidence!)}>{row.symbol}</button>
                      ) : (
                        row.symbol
                      )}
                      {row.figures?.incomplete_candles && <small>Incomplete candle coverage</small>}
                    </td>
                    {row.figures ? (
                      columns.slice(1).map((c) => <td key={c.name}>{c.show(row)}</td>)
                    ) : (
                      <td colSpan={columns.length - 1} style={{ textAlign: "left", whiteSpace: "normal" }}>
                        {note(row)}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
