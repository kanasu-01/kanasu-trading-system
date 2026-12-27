import { gain, money, rate as formatPercent } from "@/lib/display";
import type { BacktestRunResponse, BacktestSummary, BacktestTrade } from "@/types/backtest";

export function summaryItems(
  summary: BacktestSummary,
  hasSnapshot: boolean,
  beforeFees: boolean,
): Array<{
  label: string;
  value: string | number;
}> {
  const completed = [
    {
      label: "Completed Trades",
      value: summary.completed_trade_count,
    },
    {
      label: "Profitable Trades",
      value: summary.net_profitable_trade_count,
    },
    {
      label: "Losing Trades",
      value: summary.net_losing_trade_count,
    },
    {
      label: "Breakeven Trades",
      value: summary.net_breakeven_trade_count,
    },
    {
      label: "Profitable Trade Rate",
      value: formatPercent(summary.net_profitable_trade_rate_pct),
    },
  ];
  const returns = [
    {
      label: "Mean Positive Return",
      value: formatPercent(summary.mean_positive_instrument_return_pct),
    },
    {
      label: "Mean Negative Return",
      value: formatPercent(summary.mean_negative_instrument_return_pct),
    },
    {
      label: "Mean Instrument Return",
      value: formatPercent(summary.mean_instrument_return_pct),
    },
  ];
  const financial = beforeFees ? [
    {
      label: "Realized Profit before fees",
      value: gain(summary.net_realized_pnl),
    },
    {
      label: "Mean Profit before fees / Trade",
      value: gain(summary.mean_net_pnl_per_completed_trade),
    },
    {
      label: "Account change including open position",
      value: gain(summary.account_pnl),
    },
    {
      label: "Account Return",
      value: formatPercent(summary.account_return_pct),
    },
  ] : [
    {
      label: "Gross Realized PnL",
      value: gain(summary.gross_realized_pnl),
    },
    {
      label: "Net Realized PnL",
      value: gain(summary.net_realized_pnl),
    },
    {
      label: "Mean Net PnL / Trade",
      value: gain(summary.mean_net_pnl_per_completed_trade),
    },
    {
      label: "Account PnL",
      value: gain(summary.account_pnl),
    },
    {
      label: "Account Return",
      value: formatPercent(summary.account_return_pct),
    },
  ];
  return [
    ...(hasSnapshot ? [] : [...completed, ...financial]),
    ...returns,
    ...(beforeFees ? [] : [{
      label: "Completed trade charges",
      value: money(summary.completed_trade_transaction_cost_total),
    }]),
    {
      label: "Max Equity Drawdown",
      value: formatPercent(summary.max_equity_drawdown_pct),
    },
  ];
}

export function tradeColumns(result: BacktestRunResponse) {
  return [
                        { label: "Symbol", get: (r: BacktestTrade) => r.symbol },
                        { label: "Direction", get: (r: BacktestTrade) => r.direction },
                        { label: "Quantity", get: (r: BacktestTrade) => r.quantity },
                        {
                          label: "Entry",
                          type: "time",
                          get: (r: BacktestTrade) => r.entry_time,
                        },
                        {
                          label: "Entry price (INR)",
                          type: "price",
                          get: (r: BacktestTrade) => r.entry_price,
                        },
                        {
                          label: "Stop (INR)",
                          type: "price",
                          get: (r: BacktestTrade) => r.stop_price,
                        },
                        {
                          label: "Exit",
                          type: "time",
                          get: (r: BacktestTrade) => r.exit_time,
                        },
                        {
                          label: "Exit price (INR)",
                          type: "price",
                          get: (r: BacktestTrade) => r.exit_price,
                        },
                        { label: "Exit reason", get: (r: BacktestTrade) => r.exit_reason },
                        ...(result.standalone
                          ? []
                          : ([
                              {
                                label: "Gross realized PnL (INR)",
                                type: "change",
                                get: (r: BacktestTrade) => r.gross_pnl,
                                sum: true,
                              },
                              {
                                label: "Charges (INR)",
                                type: "amount",
                                get: (r: BacktestTrade) => r.transaction_cost,
                                sum: true,
                              },
                            ] as const)),
                        {
                          label: result.standalone
                            ? "Profit before fees (INR)"
                            : "Net realized PnL (INR)",
                          type: "change",
                          get: (r: BacktestTrade) => r.net_pnl,
                          sum: true,
                        },
                        {
                          label: "Instrument return (%)",
                          type: "percent",
                          get: (r: BacktestTrade) => r.instrument_return_pct,
                        },
  ] satisfies {
    label: string;
    get: (row: BacktestTrade) => string | number | null;
    type?: "time" | "amount" | "change" | "percent" | "price";
    sum?: boolean;
  }[];
}
