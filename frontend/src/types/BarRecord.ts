export interface DecisionSnapshot {
  fast_sma?: number | null;
  slow_sma?: number | null;
  [key: string]: unknown;
}

export interface BarRecord {
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;

  strategy: string;
  state: string | null;
  signal: "BUY" | "SELL" | null;

  decision_snapshot: DecisionSnapshot;
  executions: ConfirmedExecution[];
  financials: FinancialSnapshot;
  cash: number;
  equity: number;
  position_size: number;
  drawdown: number;
}

export interface ConfirmedExecution {
  action?: "Long entry" | "Short entry" | "Exit" | "Stop exit" | "Target exit";
  reason?: string;
  event: "BUY" | "SELL" | "STOP_EXIT" | "TARGET_EXIT";
  symbol: string;
  timestamp: string;
  reference_price: number;
  price: number;
  quantity: number;
  charges: { brokerage: number; taxes: number; total_cost: number };
  net_pnl: number | null;
}

export interface FinancialSnapshot {
  initial_capital: number;
  position_value: number;
  gross_realized_pnl: number;
  net_realized_pnl: number;
  gross_unrealized_pnl: number;
  unrealized_pnl: number;
  open_position_charges: number;
  total_incurred_charges: number;
  account_pnl: number;
  account_return_pct: number;
  completed_trade_count: number;
  net_profitable_trade_count: number;
  net_losing_trade_count: number;
  net_breakeven_trade_count: number;
  net_profitable_trade_rate_pct: number | null;
  mean_net_pnl_per_completed_trade: number | null;
}
