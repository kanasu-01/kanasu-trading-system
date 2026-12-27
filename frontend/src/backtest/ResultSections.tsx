import { useContext } from "react";
import { Link } from "react-router-dom";
import { SessionContext } from "@/auth/session";
import { CandleChart } from "@/components/ChartViews";
import { MetricCard } from "@/components/dashboard/MetricCard";
import { Evidence } from "@/components/MarketEvidence";
import { Orders } from "@/components/Orders";
import { fromBars } from "@/components/orderSettings";
import { RecordsTable } from "@/components/RecordsTable";
import { summaryItems, tradeColumns } from "@/components/resultTables";
import { StandaloneFacts } from "@/components/StandaloneFacts";
import { logs } from "@/diagnostics/system";
import { gain, money, rate, marketTime } from "@/lib/display";
import { PerformancePanel } from "@/PerformancePanel";
import type { BacktestRunResponse } from "@/types/backtest";
import type { Section } from "./sections";
import { Trend } from "./Trend";

type Definition = {
  name?: string;
  rules?: {
    interval?: string;
    long?: { style?: string; protectionEnabled?: boolean; sizes?: { amount: number; method: string }[] };
  };
};
type Execution = Record<"entry" | "exit", { amount: string; unit: string }> & {
  resolution?: string;
  confirmation?: string;
};
type Selection = {
  execution?: Execution;
  revision?: number;
  setup?: string;
  setup_revision?: number;
};

function parameters(result: BacktestRunResponse) {
  const params = result.strategy_params ?? {};
  const values = (params.values as Record<string, string>) ?? params;
  return Object.entries(values)
    .map(([name, value]) => name.replaceAll("_", " ") + " " + String(value))
    .join(" · ");
}

function rulesUsed(result: BacktestRunResponse) {
  const params = result.strategy_params ?? {};
  const definition = params.definition as Definition | undefined;
  const long = definition?.rules?.long;
  const execution = (params.selection as Selection | undefined)?.execution;
  return [
    definition?.name,
    definition?.rules?.interval,
    long?.style,
    long?.sizes?.map((s) => s.method + " " + s.amount).join(", "),
    long?.protectionEnabled === false && "Linked protection off",
    execution && `Slippage: entry ${execution.entry.amount} ${execution.entry.unit}, exit ${execution.exit.amount} ${execution.exit.unit}`,
    parameters(result),
  ]
    .filter(Boolean)
    .join(" · ");
}

function drawdowns(result: BacktestRunResponse) {
  let peak = result.equity_curve[0]?.equity ?? 0;
  return result.equity_curve.map((point) => {
    peak = Math.max(peak, point.equity);
    return { at: point.timestamp, value: peak ? ((peak - point.equity) / peak) * -100 : 0 };
  });
}

function Overview({ result, dataset }: { result: BacktestRunResponse; dataset: string }) {
  const s = result.summary;
  const last = result.bar_records?.at(-1);
  // Before fees counts closed trades only; an open position is listed on its own.
  const basis = result.standalone ? "Profit before fees" : "Net profit";
  const held = result.standalone?.open_position;
  const tiles: [string, string | number][] = [
    [basis, gain(result.standalone ? s.net_realized_pnl : s.account_pnl)],
    ["Return on initial capital", rate(s.account_return_pct)],
    ["Win rate", rate(s.net_profitable_trade_rate_pct)],
    ["Max drawdown", rate(s.max_equity_drawdown_pct)],
    ["Completed trades", s.completed_trade_count],
    ["Winners", s.net_profitable_trade_count],
    ["Losers", s.net_losing_trade_count],
    ["Initial capital", money(result.initial_capital)],
    ["Final equity", money(last?.equity)],
    [
      "Open position (not sold)",
      held
        ? `${held.quantity} shares · ${gain(held.unrealized_pnl)} open profit before fees at ${money(held.last_price)}, ${marketTime(held.priced_at)}`
        : !result.standalone && last?.position_size
          ? last.position_size + " · " + money(last.financials?.position_value)
          : "None",
    ],
  ];
  const rules = rulesUsed(result);
  return (
    <>
      <div className="tiles">
        {tiles.map(([label, value]) => (
          <MetricCard key={label} label={label} value={value === "N/A" ? "Not recorded" : value} />
        ))}
      </div>
      {rules && <p className="rules">{rules}</p>}
      <details>
        <summary>All recorded figures</summary>
        {!!result.bar_records?.length && (
          <PerformancePanel part="figures" dataset={dataset} records={result.bar_records} cursor={result.bar_records.length - 1} />
        )}
        <div className="tiles">
          {summaryItems(s, Boolean(result.bar_records?.length), Boolean(result.standalone)).map((item) => (
            <MetricCard key={item.label} label={item.label} value={item.value} />
          ))}
        </div>
      </details>
    </>
  );
}

export function ResultSection({ section, result }: { section: Section; result: BacktestRunResponse }) {
  const auth = useContext(SessionContext);
  const records = result.bar_records ?? [];
  const dataset = "Historical simulation · " + result.evidence_id + " · " + result.symbol;
  if (section === "overview") return <Overview result={result} dataset={dataset} />;
  if (section === "chart")
    return auth?.owner && records.length ? (
      <CandleChart
        mode="Backtest"
        trades={result.trades}
        symbol={result.symbol}
        timeframe={result.timeframe}
        records={records}
        result={result.evidence_id}
        cursor={records.length - 1}
      />
    ) : (
      <p>{records.length ? "Log in to see the price chart." : "No recorded candles to draw."}</p>
    );
  if (section === "equity")
    return result.equity_curve.length ? (
      <>
        <Trend
          name="Account value"
          tone="accent"
          format={money}
          points={result.equity_curve.map((p) => ({ at: p.timestamp, value: p.equity }))}
        />
        <Trend name="Drawdown from the preceding peak" tone="loss" format={rate} points={drawdowns(result)} />
        <RecordsTable
          rows={result.equity_curve}
          name="Equity"
          dataset={dataset}
          columns={[
            { label: "Timestamp", type: "time", get: (r) => r.timestamp },
            { label: "Equity (INR)", type: "amount", get: (r) => r.equity },
          ]}
        />
      </>
    ) : (
      <p>No equity points were returned.</p>
    );
  if (section === "trades")
    return result.trades.length ? (
      <RecordsTable rows={result.trades} name="Trades" dataset={dataset} columns={tradeColumns(result)} />
    ) : (
      <p>No completed trades were produced for this run.</p>
    );
  if (section === "orders")
    return (
      <>
        <Orders
          key={result.evidence_id}
          events={fromBars(records)}
          activity={["Backtest", result.attempt_id, result.evidence_id].join(" ")}
        />
        {!!records.length && (
          <PerformancePanel part="executions" dataset={dataset} records={records} cursor={records.length - 1} />
        )}
      </>
    );
  if (section === "data")
    return (
      <>
        <p>Candles used: {records.length || "Not recorded"}</p>
        {result.standalone ? (
          <StandaloneFacts facts={result.standalone} />
        ) : (
          <p>Figures are after the recorded charges. No coverage summary was saved with this result.</p>
        )}
        <Evidence id={result.evidence_id} />
      </>
    );
  const params = result.strategy_params ?? {};
  const definition = params.definition as Definition | undefined;
  const selection = params.selection as Selection | undefined;
  const execution = selection?.execution;
  const facts: [string, string | number | null | undefined][] = [
    ["Result ID", result.evidence_id],
    ["Status", result.status + " · Evidence " + result.evidence_status],
    ["Run ID", result.run_id],
    ["Attempt", result.attempt_id],
    ["Symbol / Timeframe", result.symbol + " / " + result.timeframe],
    ["Strategy", definition?.name ?? result.strategy_id],
    ["Strategy version", selection?.revision],
    ["Setup", selection && selection.setup + " · version " + selection.setup_revision],
    [
      "Settings",
      execution &&
        [
          "Fill check " + execution.resolution,
          execution.confirmation,
          `Slippage entry ${execution.entry.amount} ${execution.entry.unit}, exit ${execution.exit.amount} ${execution.exit.unit}`,
        ].join(" · "),
    ],
    ["Start", marketTime(result.start)],
    ["End", marketTime(result.end)],
    ["Time zone", result.timezone],
    ["Recorded parameters", parameters(result)],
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
        <Link to={`/replay?evidence=${encodeURIComponent(result.evidence_id)}`}>Replay this Backtest</Link>
        {result.attempt_id && (
          <Link to={logs + "?activity=" + encodeURIComponent(result.attempt_id)}>Activity diagnostics</Link>
        )}
      </p>
    </>
  );
}
