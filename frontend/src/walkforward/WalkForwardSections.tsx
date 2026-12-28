import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiRequest } from "@/api/apiClient";
import { ResultSection } from "@/backtest/ResultSections";
import { Trend } from "@/backtest/Trend";
import { MetricCard } from "@/components/dashboard/MetricCard";
import { RecordsTable } from "@/components/RecordsTable";
import { StandaloneFacts } from "@/components/StandaloneFacts";
import { logs } from "@/diagnostics/system";
import { gain, marketTime, money, rate } from "@/lib/display";
import type { BacktestRunResponse, StandaloneFacts as Facts } from "@/types/backtest";
import type { Section } from "./sections";

export type Sample = {
  first: string;
  last: string;
  candles: number;
  incomplete: boolean;
  profit?: number;
  return_pct?: number;
  drawdown_pct?: number;
  trades?: number;
};
export type WalkWindow = {
  index: number;
  status: "Checked" | "Not checked";
  reason: string | null;
  in_sample: Sample;
  out_sample: Sample;
};
type Slippage = { amount: string; unit: string };
export type WalkResult = {
  id: string;
  created: string;
  strategy_id: string;
  strategy: string;
  symbol: string;
  interval: string;
  timeframe: string;
  timezone: string;
  capital: number;
  software: string;
  clean: boolean;
  figures: {
    starting_capital: number;
    final_value: number;
    combined_return_pct: number;
    average_return_pct: number;
    efficiency_pct: number | null;
    worst_part_drawdown_pct: number;
    combined_drawdown_pct: number;
    profitable_parts: number;
    largest_share_pct: number | null;
    windows: number;
    not_checked: number;
    trades: number;
  };
  windows: WalkWindow[];
  curve: [string, number][];
  coverage: Facts["coverage"] | null;
  assumptions: string[];
  setup: { version: number };
  binding: {
    selection: {
      revision?: number;
      setup_revision?: number;
      execution: {
        entry: Slippage;
        exit: Slippage;
        confirmation: string;
        liquidate: boolean;
        resolution?: string | null;
      };
    };
    values: Record<string, string>;
  };
};

const plain = (value: number | null | undefined) =>
  value == null ? "Not available" : value.toFixed(2) + "%";
const parts = [
  { id: "in", name: "In-sample" },
  { id: "out", name: "Out-of-sample" },
] as const;

function drawdowns(result: WalkResult) {
  let peak = result.figures.starting_capital;
  return result.curve.map(([at, value]) => {
    peak = Math.max(peak, value);
    return { at, value: peak ? ((peak - value) / peak) * -100 : 0 };
  });
}

function Overview({ result }: { result: WalkResult }) {
  const f = result.figures;
  const tiles: [string, string | number][] = [
    ["Starting capital", money(f.starting_capital)],
    ["Combined final value", money(f.final_value)],
    ["Combined return", rate(f.combined_return_pct)],
    ["Average return", rate(f.average_return_pct)],
    ["Walk-Forward Efficiency", plain(f.efficiency_pct)],
    ["Worst drawdown of one part", plain(f.worst_part_drawdown_pct)],
    ["Drawdown of combined result", plain(f.combined_drawdown_pct)],
    ["Profitable parts", `${f.profitable_parts} of ${f.windows}`],
    ["Largest window's share", plain(f.largest_share_pct)],
    ["Number of windows", result.windows.length],
    ["Not checked windows", f.not_checked],
    ["Number of trades", f.trades],
  ];
  return (
    <>
      <div className="tiles">
        {tiles.map(([label, value]) => (
          <MetricCard key={label} label={label} value={value} />
        ))}
      </div>
      <p>
        Combined profit {gain(f.final_value - f.starting_capital)} before fees. These figures use the
        out-of-sample parts only, except Walk-Forward Efficiency, which compares both. There is no pass
        or fail: you decide.
      </p>
    </>
  );
}

function Windows({ result, dataset }: { result: WalkResult; dataset: string }) {
  const rows = result.windows.flatMap((window) =>
    parts.map((part) => ({ window, part: part.name, sample: window[`${part.id}_sample`] })),
  );
  return (
    <RecordsTable
      rows={rows}
      name="Windows"
      dataset={dataset}
      columns={[
        { label: "Window", get: (r) => r.window.index },
        { label: "Part", get: (r) => r.part },
        { label: "From", type: "time", get: (r) => r.sample.first },
        { label: "To", type: "time", get: (r) => r.sample.last },
        { label: "Return", type: "percent", get: (r) => r.sample.return_pct },
        { label: "Drawdown %", get: (r) => r.sample.drawdown_pct?.toFixed(2) },
        { label: "Trades", get: (r) => r.sample.trades },
        { label: "Candles", get: (r) => r.sample.candles },
        { label: "Candle coverage", get: (r) => (r.sample.incomplete ? "Incomplete" : "Complete") },
        {
          label: "Status",
          get: (r) => (r.window.reason ? `${r.window.status}: ${r.window.reason}` : r.window.status),
        },
      ]}
    />
  );
}

/** Trades and Orders of one chosen window and part, shown as in Backtest. */
function PartRecords({ result, section }: { result: WalkResult; section: "trades" | "orders" }) {
  const checked = result.windows.filter((w) => w.status === "Checked");
  const [window, chooseWindow] = useState(checked[0]?.index ?? 0);
  const [part, choosePart] = useState<"in" | "out">("out");
  const [loaded, load] = useState<{ key: string; value?: BacktestRunResponse; error?: string }>();
  const [attempt, retry] = useState(0);
  const address = `/walk-forward/results/${result.id}/${window}/${part}`;
  const key = address + "#" + attempt;

  useEffect(() => {
    let current = true;
    apiRequest<BacktestRunResponse>(address, undefined, "Saved window records are unavailable.").then(
      (value) => {
        if (current) load({ key, value });
      },
      (e: Error) => {
        if (current) load({ key, error: e.message });
      },
    );
    return () => {
      current = false;
    };
  }, [address, key]);

  const shown = loaded?.key === key ? loaded : undefined;
  return (
    <>
      <div className="past-filters">
        <label>
          Window{" "}
          <select value={window} onChange={(e) => chooseWindow(Number(e.target.value))}>
            {checked.map((w) => (
              <option key={w.index} value={w.index}>
                {w.index} · out-of-sample {marketTime(w.out_sample.first)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Part{" "}
          <select value={part} onChange={(e) => choosePart(e.target.value as "in" | "out")}>
            {parts.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!shown && <p role="status">Opening window records…</p>}
      {shown?.error && (
        <p role="alert">
          {shown.error} <button onClick={() => retry((n) => n + 1)}>Retry</button>
        </p>
      )}
      {shown?.value && <ResultSection key={address} section={section} result={shown.value} />}
    </>
  );
}

export function WalkForwardSection({ section, result }: { section: Section; result: WalkResult }) {
  const dataset = "Historical simulation · " + result.id + " · " + result.symbol;
  const execution = result.binding.selection.execution;
  const settings = Object.entries(result.binding.values)
    .map(([name, value]) => name.replaceAll("_", " ") + " " + value)
    .join(" · ");
  const slippage = `Entry ${execution.entry.amount} ${execution.entry.unit}, exit ${execution.exit.amount} ${execution.exit.unit}`;

  if (section === "overview") return <Overview result={result} />;
  if (section === "windows") return <Windows result={result} dataset={dataset} />;
  if (section === "equity")
    return (
      <>
        <p>Out-of-sample parts joined in date order.</p>
        <Trend
          name="Combined value"
          tone="accent"
          format={money}
          points={result.curve.map(([at, value]) => ({ at, value }))}
        />
        <Trend name="Drawdown from the preceding peak" tone="loss" format={rate} points={drawdowns(result)} />
        <RecordsTable
          rows={result.curve}
          name="Equity"
          dataset={dataset}
          columns={[
            { label: "Timestamp", type: "time", get: (r) => r[0] },
            { label: "Combined value (INR)", type: "amount", get: (r) => r[1] },
          ]}
        />
      </>
    );
  if (section === "trades" || section === "orders")
    return <PartRecords key={result.id} result={result} section={section} />;
  if (section === "data") {
    const skipped = result.windows.filter((w) => w.status !== "Checked");
    return (
      <>
        <dl className="facts">
          {(
            [
              ["Stock", result.symbol],
              ["Candle size", result.interval + " · fills checked on " + result.timeframe],
              [
                "Dates",
                result.coverage?.requested &&
                  result.coverage.requested.from + " to " + result.coverage.requested.to,
              ],
              ["Capital for every part", money(result.capital)],
              ["Slippage", slippage],
              ["Fill confirmation", execution.confirmation],
              [
                "End of evaluation",
                execution.liquidate ? "Request closure at final opening" : "Retain and value",
              ],
              ["Strategy settings", settings || "None"],
            ] as [string, string | undefined][]
          ).map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value || "Not recorded"}</dd>
            </div>
          ))}
        </dl>
        {!!skipped.length && (
          <div role="alert">
            <strong>Windows not checked</strong>
            <ul>
              {skipped.map((w) => (
                <li key={w.index}>
                  Window {w.index}: {w.reason}
                </li>
              ))}
            </ul>
          </div>
        )}
        {result.coverage ? (
          <StandaloneFacts
            facts={{
              before_fees: true,
              coverage: result.coverage,
              assumptions: result.assumptions,
              open_position: null,
            }}
          />
        ) : (
          <p>No coverage summary was saved with this result.</p>
        )}
      </>
    );
  }
  const facts: [string, string | number | null | undefined][] = [
    ["Result ID", result.id],
    ["Run at", marketTime(result.created)],
    ["Strategy", result.strategy],
    ["Strategy version", result.binding.selection.revision],
    ["Setup version", result.setup.version],
    ["Symbol / Candle size", result.symbol + " / " + result.interval],
    ["Time zone", result.timezone],
    ["Window lengths", "300 candles in-sample, then 150 out-of-sample, moving 150"],
    ["Recorded parameters", settings || "None"],
    ["Software", result.software + (result.clean ? "" : " with uncommitted changes")],
  ];
  return (
    <>
      <dl className="facts">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value || "Not recorded"}</dd>
          </div>
        ))}
      </dl>
      <p className="links">
        <Link to={logs + "?activity=" + encodeURIComponent(result.id)}>Activity diagnostics</Link>
      </p>
    </>
  );
}
