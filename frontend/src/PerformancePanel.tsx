import { RecordsTable } from "@/components/RecordsTable";
import { money, gain, marketTime, rate as percent } from "@/lib/display";
import type { BarRecord } from "./types/BarRecord";
type Props = { dataset: string; records: BarRecord[]; cursor: number };

export function PerformancePanel({ records, cursor, dataset }: Props) {
  const bar = records[cursor];
  const info = bar?.financials;
  if (!info || !bar.executions) {
    return <p>Recorded executions and financial position unavailable.</p>;
  }

  const metrics = {
    "Initial capital": money(info.initial_capital),
    Cash: money(bar.cash),
    "Account equity": money(bar.equity),
    "Account PnL": gain(info.account_pnl),
    "Account Return": percent(info.account_return_pct),
    "Open quantity": bar.position_size,
    "Position value": money(info.position_value),
    "Gross unrealized PnL": gain(info.gross_unrealized_pnl),
    "Open entry charges": money(info.open_position_charges),
    "Net unrealized PnL": gain(info.unrealized_pnl),
    "Gross Realized PnL": gain(info.gross_realized_pnl),
    "Net Realized PnL": gain(info.net_realized_pnl),
    "Total incurred charges": money(info.total_incurred_charges),
    "Mean Net PnL / Trade": gain(info.mean_net_pnl_per_completed_trade),
    "Profitable Trade Rate": percent(info.net_profitable_trade_rate_pct),
    "Completed Trades": info.completed_trade_count,
    "Profitable Trades": info.net_profitable_trade_count,
    "Losing Trades": info.net_losing_trade_count,
    "Breakeven Trades": info.net_breakeven_trade_count,
    "Close mark": bar.close,
  };
  const fills = records
    .slice(0, cursor + 1)
    .flatMap((record) => record.executions);
  return (
    <section className="space-y-3 text-sm" aria-label="Simulated account">
      <h3 className="font-semibold">
        Simulated account · {marketTime(bar.timestamp)} · Return on initial
        capital
      </h3>
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg bg-slate-800 sm:grid-cols-3 xl:grid-cols-5">
        {Object.entries(metrics).map(([label, value]) => (
          <div key={label} className="bg-slate-900 p-3">
            <dt className="text-xs text-slate-400">{label}</dt>
            <dd className="break-words font-medium tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      {!info.completed_trade_count && (
        <p className="text-slate-400">
          Trade averages and win rate require a completed trade.
        </p>
      )}
      <h3 className="font-semibold">Confirmed simulated executions</h3>
      {!fills.length ? (
        <p>No executions yet.</p>
      ) : (
        <RecordsTable
          name="Executions"
          dataset={dataset + " · through " + bar.timestamp}
          rows={fills}
          columns={[
            { label: "Time", type: "time", get: (r) => r.timestamp },
            { label: "Event", get: (r) => r.event },
            { label: "Qty", get: (r) => r.quantity },
            { label: "Fill price (INR)", type: "price", get: (r) => r.price },
            {
              label: "Brokerage (INR)",
              type: "amount",
              get: (r) => r.charges.brokerage,
              sum: true,
            },
            {
              label: "Taxes (INR)",
              type: "amount",
              get: (r) => r.charges.taxes,
              sum: true,
            },
            {
              label: "Charges (INR)",
              type: "amount",
              get: (r) => r.charges.total_cost,
              sum: true,
            },
            {
              label: "Trade net PnL (INR)",
              type: "change",
              get: (r) => r.net_pnl,
            },
          ]}
        />
      )}
    </section>
  );
}
