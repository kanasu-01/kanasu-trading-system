import { formatFillPrice } from "@/chart/utils/price";
import type { BarRecord } from "./types/BarRecord";

const currency = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
});
const money = (value: number | null) =>
  value === null ? "N/A" : currency.format(Math.abs(value) < 0.005 ? 0 : value);
const percent = (value: number | null) =>
  value === null ? "N/A" : `${value.toFixed(2)}%`;

type Props = { records: BarRecord[]; cursor: number };

export function PerformancePanel({ records, cursor }: Props) {
  const bar = records[cursor];
  const info = bar?.financials;
  if (!info || !bar.executions) {
    return <p>Recorded executions and financial position unavailable.</p>;
  }

  const metrics = {
    "Initial capital": money(info.initial_capital),
    Cash: money(bar.cash),
    "Account equity": money(bar.equity),
    "Account PnL": money(info.account_pnl),
    "Account Return": percent(info.account_return_pct),
    "Open quantity": bar.position_size,
    "Position value": money(info.position_value),
    "Gross unrealized PnL": money(info.gross_unrealized_pnl),
    "Open entry charges": money(info.open_position_charges),
    "Net unrealized PnL": money(info.unrealized_pnl),
    "Gross Realized PnL": money(info.gross_realized_pnl),
    "Net Realized PnL": money(info.net_realized_pnl),
    "Total incurred charges": money(info.total_incurred_charges),
    "Mean Net PnL / Trade": money(info.mean_net_pnl_per_completed_trade),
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
      <h3 className="font-semibold">Simulated account · {bar.timestamp}</h3>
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
        <div className="max-h-56 overflow-auto">
          <table className="w-full whitespace-nowrap text-left tabular-nums">
            <thead className="sticky top-0 bg-slate-900 text-slate-400">
              <tr>
                {[
                  "Time",
                  "Event",
                  "Qty",
                  "Fill price",
                  "Brokerage",
                  "Taxes",
                  "Charges",
                  "Trade net PnL",
                ].map((label) => (
                  <th key={label} className="p-2">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {fills.map((fill, index) => (
                <tr className="border-b border-slate-800" key={index}>
                  <td className="p-2">{fill.timestamp}</td>
                  <td className="p-2">{fill.event}</td>
                  <td className="p-2">{fill.quantity}</td>
                  <td className="p-2">{formatFillPrice(fill.price)}</td>
                  <td className="p-2">{money(fill.charges.brokerage)}</td>
                  <td className="p-2">{money(fill.charges.taxes)}</td>
                  <td className="p-2">{money(fill.charges.total_cost)}</td>
                  <td className="p-2">{money(fill.net_pnl)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
