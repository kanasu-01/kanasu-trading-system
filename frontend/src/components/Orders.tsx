import { ProfileChoice } from "./FinancialProfiles";
import { useState } from "react";
import { apiRequest } from "@/api/apiClient";
import { compatible, type Settings } from "./orderSettings";
import { Select, Field } from "@/strategies/Fields";
import type { Side } from "@/strategies/model";
import "./orders.css";

export type Terms = {
  kind?: string;
  validity?: string;
  limit?: string;
  trigger?: string;
  offset?: number;
  targetValidity?: string;
};
export function Instructions({
  side,
  set,
}: {
  side: Side;
  set: (s: Side) => void;
}) {
  const protection = side.protectionOrder ?? {};
  const validity = ["DAY", "GTC"];
  return (
    <div className="order-grid">
      {(["entryOrder", "exitOrder"] as const).map((key) => {
        const terms = side[key] ?? {};
        const name = key === "entryOrder" ? "Entry" : "Exit";
        const change = (values: Terms) =>
          set({ ...side, [key]: { ...terms, ...values } });
        const kind = terms.kind ?? "MKT";
        return (
          <fieldset key={key}>
            <legend>{name} order</legend>
            <Select
              label={name + " type"}
              value={kind}
              options={["MKT", "L", "SL-M", "SL"]}
              set={(kind) =>
                change({ kind, limit: undefined, trigger: undefined })
              }
            />
            <Select
              label={name + " validity"}
              options={[...validity, "IOC"]}
              value={terms.validity ?? "DAY"}
              set={(validity) => change({ validity })}
            />
            {kind.startsWith("SL") && (
              <Field
                label={name + " trigger ₹"}
                value={terms.trigger}
                set={(trigger) => change({ trigger })}
              />
            )}
            {["L", "SL"].includes(kind) && (
              <Field
                label={name + " limit ₹"}
                value={terms.limit}
                set={(limit) => change({ limit })}
              />
            )}
          </fieldset>
        );
      })}
      <fieldset>
        <legend>Linked protection</legend>
        <Select
          label="Protective order"
          options={["SL-M", "SL"]}
          value={protection.kind ?? "SL-M"}
          set={(kind) =>
            set({
              ...side,
              protectionOrder: { ...protection, kind, offset: 0 },
            })
          }
        />
        {protection.kind === "SL" && (
          <Field
            label="Limit offset in ticks"
            value={protection.offset}
            set={(offset) =>
              set({
                ...side,
                protectionOrder: { ...protection, offset: Number(offset) },
              })
            }
          />
        )}
        {(["validity", "targetValidity"] as const).map((key) => (
          <Select
            key={key}
            label={key === "validity" ? "Stop validity" : "Target validity"}
            options={validity}
            value={protection[key] ?? "DAY"}
            set={(v) =>
              set({ ...side, protectionOrder: { ...protection, [key]: v } })
            }
          />
        ))}
      </fieldset>
      <p>
        MKT uses the next eligible price. L sets a limit. SL-M triggers a market
        order and SL triggers a limit order. GTC is for positional trades. IOC
        allows one attempt.
      </p>
    </div>
  );
}

export function Assumptions({
  value,
  set,
  interval,
  fees = true,
}: {
  value: Settings;
  set: (s: Settings) => void;
  interval: string;
  fees?: boolean;
}) {
  const intervals = compatible(interval);
  return (
    <fieldset className="order-settings">
      <legend>Simulated execution</legend>
      <div className="order-grid">
        <Select
          label="Execution interval"
          value={value.resolution}
          options={intervals}
          set={(resolution) => set({ ...value, resolution })}
        />
        <Select
          label="Limit confirmation"
          value={value.confirmation}
          options={["Beyond", "Touch"]}
          set={(confirmation) => set({ ...value, confirmation })}
        />
        {(["entry", "exit"] as const).map((key) => (
          <div key={key}>
            <Select
              label={key + " slippage"}
              value={value[key].unit}
              options={["Percent", "Points", "Ticks", "Zero"]}
              set={(unit) =>
                set({
                  ...value,
                  [key]: {
                    unit,
                    amount:
                      unit === "Zero" ? "0" : unit === "Percent" ? "0.05" : "1",
                  },
                })
              }
            />
            {value[key].unit !== "Zero" && (
              <Field
                label={key + " amount"}
                value={value[key].amount}
                set={(amount) =>
                  set({ ...value, [key]: { ...value[key], amount } })
                }
              />
            )}
          </div>
        ))}
        <label>
          End of evaluation
          <select
            value={value.liquidate ? "close" : "retain"}
            onChange={(e) =>
              set({ ...value, liquidate: e.target.value === "close" })
            }
          >
            <option value="retain">Retain and value</option>
            <option value="close">Request closure at final opening</option>
          </select>
        </label>
      </div>
      <p>
        Signals on completed {interval} candles. Coarser execution data
        increases uncertainty. Beyond requires one tick past the limit. Touch
        accepts the limit itself.
      </p>
      <p>Assumes sufficient liquidity for the full quantity.</p>
      {fees ? (
        <ProfileChoice
          value={value.charges}
          set={(charges) => set({ ...value, charges })}
        />
      ) : (
        <p>Standalone Backtests show Profit before fees.</p>
      )}
      {!intervals.includes(value.resolution) && (
        <p role="alert">Select a compatible execution interval.</p>
      )}
    </fieldset>
  );
}

export type OrderEvent = {
  sequence: number;
  at: string;
  order: string;
  position: string;
  strategy: string;
  revision: number;
  side: string;
  purpose: string;
  instrument: string;
  kind: string;
  validity: string;
  status: string;
  reason: string;
  price?: number;
  quantity: number;
  filled: number;
  remaining: number;
  activity?: string;
  account?: string;
  [key: string]: unknown;
};
export function Orders({
  events,
  activity,
}: {
  events: OrderEvent[];
  activity: string;
}) {
  const [query, change] = useState("");
  const [page, go] = useState(0);
  const results = events.filter((e) =>
    query
      .toLowerCase()
      .trim()
      .split(/\s+/)
      .every((term) =>
        [activity, ...Object.values(e)].join(" ").toLowerCase().includes(term),
      ),
  );
  const offset =
    Math.min(page, Math.max(0, Math.ceil(results.length / 25) - 1)) * 25;
  const warnings = events.filter((e) => e.status === "Warning");
  const trades = new Set(
    events
      .filter((e) => e.status === "Filled")
      .map((e) => [e.account, e.position].join("/")),
  );
  const affected = new Set(
    warnings.map((e) => [e.account, e.position].join("/")),
  );
  return (
    <details className="order-settings">
      <summary>Order history · {events.length} events</summary>
      <p>{activity} · Simulated · Sufficient liquidity assumed</p>
      {events.some(
        (e) =>
          e.incomplete ||
          (e.proceeds_release === "Unresolved" && !e.settlement_assumed) ||
          e.delivery_due === "Unresolved",
      ) && (
        <p role="alert">
          Incomplete financial evidence. Results include known amounts only.
          Check outstanding charges and settlement.
        </p>
      )}
      {events.some(
        (e) => e.settlement_assumed && e.proceeds_release === "Unresolved",
      ) && (
        <p>
          Sale proceeds are pending. They are assumed available at the start of
          the next trading session.
        </p>
      )}
      {warnings.length > 0 && (
        <p>
          {warnings.length} uncertain sequences · {affected.size} of{" "}
          {trades.size} positions affected
        </p>
      )}
      {events.length === 0 ? (
        <p>No recorded order events. Earlier results may lack order details.</p>
      ) : (
        <>
          <Field
            label="Filter by activity, strategy, revision, instrument, date, type, side or status"
            value={query}
            set={(q) => {
              change(q);
              go(0);
            }}
          />
          <p>{results.length} matching events</p>
          {results.slice(offset, offset + 25).map((e) => (
            <details
              key={[e.activity, e.account, e.order, e.sequence].join(":")}
            >
              <summary>
                {e.at} · {e.order} · {e.side} {e.purpose} · {e.status}{" "}
                {e.price != null ? "₹" + e.price : ""} {e.reason}
              </summary>
              <dl>
                {Object.entries(e)
                  .filter(([, v]) => v != null)
                  .map(([k, v]) => (
                    <div key={k}>
                      <dt>{k.replaceAll("_", " ")}</dt>
                      <dd>
                        {v !== null &&
                        typeof v === "object" &&
                        !Array.isArray(v)
                          ? Object.entries(v).map(([name, amount]) => (
                              <div key={name}>
                                {name} · ₹{String(amount)}
                              </div>
                            ))
                          : Array.isArray(v)
                            ? v.join(", ")
                            : typeof v === "number" &&
                                [
                                  "cash",
                                  "equity",
                                  "realized_net",
                                  "unrealized_net",
                                  "available_funds",
                                  "outstanding_proceeds",
                                  "position_value",
                                  "gross_result",
                                  "net_result",
                                  "slippage_impact",
                                ].includes(k)
                              ? v.toLocaleString("en-IN", {
                                  style: "currency",
                                  currency: "INR",
                                })
                              : String(v)}
                      </dd>
                    </div>
                  ))}
              </dl>
            </details>
          ))}
          {offset > 0 && (
            <button type="button" onClick={() => go(offset / 25 - 1)}>
              Previous events
            </button>
          )}
          {offset + 25 < results.length && (
            <button type="button" onClick={() => go(offset / 25 + 1)}>
              Next events
            </button>
          )}
        </>
      )}
    </details>
  );
}
type Balances = {
  account: string;
  as_of: string;
  consolidated: Record<string, { quantity: number; average: number }>;
  pending: string[];
  restrictions: string[];
  valuation: string[];
  limits: Record<string, string | number | boolean | null>;
  measured_limits?: Record<
    string,
    { actual: number | null; remaining: number | null; status: string }
  >;
  positions: {
    symbol: string;
    strategy: string;
    revision: string;
    product: string;
    exposure: number;
    marked_at: string;
  }[];
  [key: string]: unknown;
};
function AccountDetails({ state }: { state: Balances }) {
  const money = (n: number) =>
    n.toLocaleString("en-IN", { style: "currency", currency: "INR" });
  const limitValue = (key: string, v: number | string | null) =>
    v === null
      ? "Unavailable"
      : key === "daily_amount"
        ? money(Number(v))
        : ["daily_percent", "utilization", "drawdown"].includes(key)
          ? Number(v).toLocaleString("en-IN", { maximumFractionDigits: 4 }) +
            "%"
          : String(v);
  return (
    <details>
      <summary>Simulated funds and risk · {state.account}</summary>
      <p>Recorded at {state.as_of}</p>
      {[...state.restrictions, ...state.pending, ...state.valuation].map(
        (reason, i) => (
          <p role="status" key={i}>
            {reason}
          </p>
        ),
      )}
      <dl>
        {Object.entries(state)
          .filter(
            ([k]) =>
              ![
                "consolidated",
                "positions",
                "valuation",
                "account",
                "as_of",
                "pending",
                "restrictions",
                "limits",
                "measured_limits",
              ].includes(k),
          )
          .map(([key, v]) => (
            <div key={key}>
              <dt>{key.replaceAll("_", " ")}</dt>
              <dd>
                {typeof v !== "number"
                  ? "Unavailable"
                  : key === "utilization" || key === "drawdown_percent"
                    ? v.toFixed(2) + "%"
                    : key === "completed_today"
                      ? v
                      : money(v)}
              </dd>
            </div>
          ))}
      </dl>
      <h4>Account limits</h4>
      {Object.entries(state.limits).map(([key, value]) => (
        <p key={key}>
          {key.replaceAll("_", " ")} ·{" "}
          {value === null || value === false
            ? "Disabled"
            : value === true
              ? "Active"
              : limitValue(key, value)}
          {state.measured_limits?.[key] && (
            <span>
              {" "}
              · {state.measured_limits[key].status} · Current{" "}
              {limitValue(key, state.measured_limits[key].actual)} · Remaining{" "}
              {limitValue(key, state.measured_limits[key].remaining)}
            </span>
          )}
        </p>
      ))}
      {Object.entries(state.consolidated ?? {}).map(([symbol, line]) => (
        <p key={symbol}>
          {symbol} · {line.quantity} shares · average {money(line.average)}
        </p>
      ))}
      {state.positions.map((p, i) => (
        <p key={i}>
          {p.symbol} · {p.product} · {p.strategy} revision {p.revision} ·{" "}
          {money(p.exposure)} · {p.marked_at}
        </p>
      ))}
    </details>
  );
}
export function PaperOrders() {
  const [financial, inspect] = useState<Balances | null>();
  const [failed, financialError] = useState(false);
  const [events, show] = useState<OrderEvent[]>();
  const [error, report] = useState(false);
  return (
    <div className="order-settings">
      <p>
        Market buys prefer the ask and sales prefer the bid. A current last
        trade may serve as a fallback. The simulation assumes sufficient
        liquidity. The registered strategy's confirmation, slippage and charge
        rules apply. Closing this view does not cancel an order.
      </p>
      <button
        type="button"
        onClick={async () => {
          try {
            show(
              await apiRequest<OrderEvent[]>(
                "/orders/paper",
                undefined,
                "Check Paper history.",
              ),
            );
            report(false);
          } catch {
            report(true);
            show(undefined);
          }
        }}
      >
        Refresh Paper orders
      </button>
      {error && (
        <p role="alert">
          Paper order history unavailable. Check account recovery.
        </p>
      )}
      <button
        type="button"
        onClick={async () => {
          try {
            inspect(
              await apiRequest<Balances | null>(
                "/orders/paper/financial",
                undefined,
                "Check Paper balances.",
              ),
            );
            financialError(false);
          } catch {
            inspect(undefined);
            financialError(true);
          }
        }}
      >
        Refresh funds and risk
      </button>
      {failed && (
        <p role="alert">Check Paper account recovery before using balances.</p>
      )}
      {financial === null && <p>No Paper account recorded.</p>}
      {financial && <AccountDetails state={financial} />}
      {events && <Orders events={events} activity="Paper Trading" />}
    </div>
  );
}
