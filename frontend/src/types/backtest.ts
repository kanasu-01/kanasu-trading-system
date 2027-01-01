import type { BarRecord } from "./BarRecord";

export interface MarketConfig {
  id: string;
  name: string;
}

export interface SymbolConfig {
  symbol: string;
  exchange: string;
}

export interface TimeframeConfig {
  id: string;
  label: string;
}

export type SavedSelection = {
  execution?: import("@/components/orderSettings").Settings;
  identity: string;
  revision: number;
  selected?: string | null;
  set_revision?: number | null;
  overrides?: Record<string, string>;
};
export interface StrategyConfig {
  selection?: SavedSelection;
  signal?: string;
  interval?: string;
  values?: Record<string, string>;
  configurable?: string[];
  id: string;
  name: string;
}

export interface BacktestConfigResponse {
  markets: MarketConfig[];
  symbols: SymbolConfig[];
  timeframes: TimeframeConfig[];
  strategies: StrategyConfig[];
  timezones: string[];
}

export interface SMACrossoverParams {
  fast_period: number;
  slow_period: number;
}

export interface BacktestRunRequest {
  instrument_id?: string;
  symbol: string;
  timeframe: string;
  strategy_id: string;
  start: string;
  end: string;
  timezone: string;
  initial_capital: number;
  strategy_params: SMACrossoverParams | SavedSelection;
}

export interface BacktestSummary {
  completed_trade_count: number;
  net_profitable_trade_count: number;
  net_losing_trade_count: number;
  net_breakeven_trade_count: number;
  net_profitable_trade_rate_pct: number;
  mean_positive_instrument_return_pct: number;
  mean_negative_instrument_return_pct: number;
  mean_instrument_return_pct: number;
  gross_realized_pnl: number;
  net_realized_pnl: number;
  mean_net_pnl_per_completed_trade: number;
  completed_trade_transaction_cost_total: number;
  account_pnl: number;
  account_return_pct: number;
  max_equity_drawdown_pct: number;
}

export interface BacktestEquityPoint {
  timestamp: string;
  equity: number;
}

export interface BacktestTrade {
  symbol: string;
  entry_time: string;
  entry_price: number;
  exit_time: string;
  exit_price: number;
  stop_price: number | null;
  quantity: number;
  direction: string;
  exit_reason: string;
  net_pnl: number;
  gross_pnl: number;
  transaction_cost: number;
  instrument_return_pct: number;
}

export interface StandaloneFacts {
  before_fees: boolean;
  coverage: {
    requested?: { from: string; to: string };
    observed?: { start: string; end: string };
    warmup?: { start: string; end: string } | null;
    gaps?: {
      period: string;
      interval: string;
      start: string;
      end: string;
      reason: string;
    }[];
    no_trades?: { start: string; end: string }[];
    excluded_sessions?: { date: string; reason: string }[];
    special_sessions?: { start: string; end: string; source: string }[];
    uncovered_years?: number[];
    assumed_sessions?: number;
  };
  assumptions: string[];
  open_position: {
    quantity: number;
    entry_price: number;
    last_price: number;
    priced_at: string;
    unrealized_pnl: number;
  } | null;
}

export interface BacktestRunResponse {
  standalone?: StandaloneFacts;
  run_id: string;
  evidence_id: string;
  evidence_status: "ACCEPTED" | "INCOMPLETE" | "FAILED";
  attempt_id: string | null;
  strategy_params: Record<string, unknown> | null;
  initial_capital: number | null;
  bar_records: BarRecord[] | null;
  status: "completed";
  symbol: string;
  timeframe: string;
  strategy_id: string;
  start: string;
  end: string;
  timezone: string;
  summary: BacktestSummary;
  equity_curve: BacktestEquityPoint[];
  trades: BacktestTrade[];
}

export interface SavedBacktestOption {
  evidence_id: string;
  created_at: string;
  symbol: string;
  timeframe: string | null;
  status: string;
}
