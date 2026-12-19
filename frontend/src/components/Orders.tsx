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
}: {
  value: Settings;
  set: (s: Settings) => void;
  interval: string;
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
      <p>
        Assumes sufficient liquidity for the full quantity. Simulated brokerage
        0.03% up to ₹20 per order plus 0.05% tax on turnover.
      </p>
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
                      <dd>{Array.isArray(v) ? v.join(", ") : String(v)}</dd>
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
export function PaperOrders() {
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
      {events && <Orders events={events} activity="Paper Trading" />}
    </div>
  );
}
