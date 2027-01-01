import { createContext } from "react";
import { apiRequest } from "@/api/apiClient";
export type Num = number | { parameter: string };
export type Expr = {
  op: string;
  args?: Expr[];
  value?: Num;
  study?: { name: string; params: Num[]; source?: string };
  output?: number;
  offset?: Num;
  length?: Num;
};
export type Level = { basis: string; amount: Expr };
export type Adjustment = Level & { when?: Expr; activation?: Num };
export type Protection = {
  adjustments?: Adjustment[];
  when?: Expr;
  stop?: Level;
  target?: Level;
};
export type Size = {
  when?: Expr;
  method: string | { parameter: string };
  amount?: Num;
};
import type { Terms } from "@/components/Orders";
export type Side = {
  entryOrder?: Terms;
  exitOrder?: Terms;
  protectionOrder?: Terms;
  entry?: Expr;
  exit?: Expr;
  repeat?: boolean | { parameter: string };
  sizes?: Size[];
  protections?: Protection[];
  protectionEnabled?: boolean;
};
export type Moment = { basis: string; minutes?: Num };
export type Schedule = {
  when?: Expr;
  weekdays?: number[];
  expiry?: string;
  windows: { start: Moment; end: Moment }[];
};
export type Limit = {
  when?: Expr;
  measure: string;
  unit: string;
  threshold?: Num;
  activation?: Num;
  response: string;
};
export type Contract = {
  underlying?: string;
  kind: string;
  expiry?: string;
  date_of_expiry?: string;
  side?: string;
  strike?: Num;
  money?: string;
  steps?: Num;
  timing?: string;
};
export type Rules = {
  style?: string;
  signal?: string;
  execution?: string;
  interval?: string;
  rule?: Contract;
  long?: Side;
  short?: Side;
  limits?: Limit[];
  schedules?: Schedule[];
  cutoff?: Moment;
  leave?: Moment;
  maxMinutes?: Num;
  maxCandles?: Num;
  maxSessions?: Num;
  cooldown?: Num;
  stopCooldown?: Num;
};
export type Param = {
  name: string;
  description?: string;
  kind: string;
  default: string;
  minimum?: string;
  maximum?: string;
  step?: string;
  choices?: string[];
  configurable?: boolean;
  optimize?: boolean;
  candidates?: string[];
  below?: string;
};
export type Draft = {
  name: string;
  description: string;
  category: string;
  parameters: Param[];
  rules: Rules;
  execution_mode?: "Same instrument" | "Separate instrument" | "Contract rule";
};
export type Setup = {
  name: string;
  revision: number;
  exchange: string;
  signal: string;
  execution?: string | null;
  underlying?: string | null;
  interval: string;
  overrides: Record<string, string>;
  capital: number;
  settings: import("@/components/orderSettings").Settings;
  stocks?: Stock[];
  stock_list?: "NIFTY 50" | null;
  list_date?: string | null;
};
export type Stock = { instrument: string; symbol: string; listed: string | null };
export const stocksLabel = (setup: { stocks?: Stock[]; stock_list?: string | null; symbol?: string }) =>
  (setup.stocks?.length ?? 0) > 1
    ? `${setup.stock_list ?? "Several stocks"} (${setup.stocks!.length} stocks)`
    : setup.stocks?.[0]?.symbol ?? setup.symbol ?? "";
export type Entry = {
  exchange?: string;
  instrumentType?: string;
  id: string;
  version: number;
  changed: number;
  draft: string | null;
  incompatible: string[];
  record: null | {
    name: string;
    category: string;
    description: string;
    favorite: boolean;
    state: string;
    revisions: { definition: Draft; saved: number }[];
    sets: Record<
      string,
      { name: string; versions: Record<string, string>[]; deleted: boolean }
    >;
    default?: string;
    setups?: Record<string, Setup[]>;
  };
};
export type Review = {
  alternatives?: {
    total: number;
    excluded: number | null;
    examples: Record<string, string>[];
  };
  history?: number;
  values?: Record<string, string>;
  summary?: string[];
  issues: { field: string; message: string }[];
};
export const Names = createContext<string[]>([]);
export function post<T>(path: string, data: object) {
  return apiRequest<T>(
    "/strategies/" + path,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
      signal: AbortSignal.timeout(15000),
    },
    "Unable to verify changes. Check saved work before retrying.",
  );
}
