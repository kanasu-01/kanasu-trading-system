import { useContext, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { intervals } from "@/chart/model";
import { Amount, Expression, Field, Rows, Select, When } from "./Fields";
import { CatalogueChoice } from "@/components/CatalogueChoice";
import { type Catalogue, type Listing } from "@/components/MarketSearch";
import { Instructions } from "@/components/Orders";
import { useMarket } from "@/components/useMarket";
import { Names } from "./model";
import type { Contract, Draft, Moment, Rules, Side } from "./model";

const emptyListings: Listing[] = [];

function Clock({
  label,
  value,
  set,
}: {
  label: string;
  value?: Moment;
  set: (v: Moment) => void;
}) {
  const names = useContext(Names);
  const basis = value?.basis ?? "";
  return (
    <fieldset>
      <legend>{label}</legend>
      <Select
        label="Anchor"
        options={["IST", "After open", "Before close"]}
        value={basis}
        set={(basis) => set({ basis })}
      />
      {basis === "IST" && names.length > 0 && (
        <Select
          label="Time source"
          options={["Direct value", ...names]}
          value={
            typeof value?.minutes === "object"
              ? value.minutes.parameter
              : "Direct value"
          }
          set={(v) =>
            set({
              basis,
              minutes: v === "Direct value" ? undefined : { parameter: v },
            })
          }
        />
      )}
      {basis === "IST" && typeof value?.minutes !== "object" ? (
        <label>
          Time in IST
          <input
            type="time"
            value={
              value?.minutes == null
                ? ""
                : [Math.floor(value.minutes / 60), value.minutes % 60]
                    .map((s) => String(s).padStart(2, "0"))
                    .join(":")
            }
            onChange={(e) =>
              set({
                basis,
                minutes: e.target.value
                  ? e.target.valueAsNumber / 60000
                  : undefined,
              })
            }
          />
        </label>
      ) : (
        <Amount
          label="Minutes"
          value={value?.minutes}
          set={(minutes) => set({ basis, minutes })}
        />
      )}
    </fieldset>
  );
}
function Instruments({
  r,
  update,
  template,
  setTemplate,
}: {
  r: Rules;
  update: (v: Partial<Rules>) => void;
  template?: Draft["execution_mode"];
  setTemplate: (mode: Draft["execution_mode"], rule?: Contract) => void;
}) {
  const [historical, includeHistorical] = useState(false);
  const { data, status } = useMarket<Catalogue>(template ? "" : "/market?historical=true");
  const market = data?.items ?? emptyListings;
  const { choices, executionChoices, referenceChoices, byId } = useMemo(() => {
    const current = market.filter((item) => item.use !== "Outside verified trading life");
    const latest = [...market].sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
    const byId = new Map(latest.map((item) => [item.id, item]));
    for (const item of current) byId.set(item.id, item);
    const choices = historical ? market : current;
    return {
      choices,
      executionChoices: choices.filter((item) => item.kind !== "Index"),
      referenceChoices: choices.filter((item) => item.kind === "Index" || item.kind === "Equity"),
      byId,
    };
  }, [market, historical]);
  const rule = r.rule;
  const signal = byId.get(r.signal ?? "");
  function change(p: Partial<Contract>) {
    if (rule) update({ rule: { ...rule, ...p } });
  }
  function instrument(label: string, key: "signal" | "execution") {
    return (
      <CatalogueChoice
        label={label}
        value={r[key]}
        selected={byId.get(r[key] ?? "")}
        items={key === "execution" ? executionChoices : choices}
        choose={(id) => update({ [key]: id })}
      />
    );
  }
  return (
    <>
      {status}
      {data && !market.length && (
        <p role="status">
          No instrument list loaded. <Link to="/control-panel">Open Instrument Master</Link>
        </p>
      )}
      {market.length > 0 && (
        <label>
          <input
            type="checkbox"
            checked={historical}
            onChange={(event) => includeHistorical(event.target.checked)}
          />
          Include historical listings
        </label>
      )}
      <div className="gridfields">
        {!template && instrument("Signal instrument", "signal")}
        {!template && (
        <Select
          label="Candle interval"
          options={intervals}
          value={r.interval}
          set={(interval) => update({ interval })}
        />
        )}
        {template ? (
          <Select
            label="Execution relationship"
            options={["Same instrument", "Separate instrument", "Contract rule"]}
            value={template}
            set={(mode) => setTemplate(mode as Draft["execution_mode"],
              mode === "Contract rule" ? { kind: "Future" } : undefined)}
          />
        ) : (
        <Select
          label="Execution choice"
          options={["Listed instrument", "Future", "Option"]}
          value={rule?.kind ?? "Listed instrument"}
          set={(kind) =>
            update({
              rule:
                kind === "Listed instrument"
                  ? undefined
                  : { kind, underlying: signal?.underlying ?? r.signal },
              execution: undefined,
            })
          }
        />
        )}
        {template === "Contract rule" && rule && (
          <Select
            label="Contract type"
            options={["Future", "Option"]}
            value={rule.kind}
            set={(kind) => update({ rule: { kind } })}
          />
        )}
        {!rule ? !template && (
          <>
            {instrument("Execution instrument", "execution")}
            <button
              disabled={!signal || signal.kind === "Index"}
              onClick={() => update({ execution: r.signal })}
            >
              Use same instrument
            </button>
          </>
        ) : (
          <>
            {!template && <CatalogueChoice
              label="Reference instrument"
              value={rule.underlying}
              selected={byId.get(rule.underlying ?? "")}
              items={referenceChoices}
              choose={(underlying) => change({ underlying })}
            />}
            <Select
              label="Expiry"
              value={rule.expiry}
              options={
                rule.kind === "Future"
                  ? ["Fixed", "Near month", "Next month", "Far month"]
                  : [
                      "Fixed",
                      "Nearest",
                      "Current weekly",
                      "Next weekly",
                      "Current monthly",
                      "Next monthly",
                    ]
              }
              set={(expiry) => change({ expiry, date_of_expiry: undefined })}
            />
            {rule.expiry === "Fixed" && (
              <label>
                Expiry date
                <input
                  type="date"
                  value={rule.date_of_expiry ?? ""}
                  onChange={(e) => change({ date_of_expiry: e.target.value })}
                />
              </label>
            )}
            {rule.kind === "Option" && (
              <>
                <Select
                  label="Option"
                  value={rule.side}
                  options={["Call", "Put"]}
                  set={(side) => change({ side })}
                />
                <Select
                  label="Strike rule"
                  value={rule.money ?? "ATM"}
                  options={["ATM", "Fixed", "ITM", "OTM"]}
                  set={(money) =>
                    change({ money, strike: undefined, steps: undefined })
                  }
                />
                {rule.money === "Fixed" ? (
                  <Amount
                    label="Strike"
                    value={rule.strike}
                    set={(strike) => change({ strike })}
                  />
                ) : (
                  ["ITM", "OTM"].includes(rule.money ?? "") && (
                    <Amount
                      label="Listed steps"
                      value={rule.steps}
                      set={(steps) => change({ steps })}
                    />
                  )
                )}
              </>
            )}
          </>
        )}
      </div>
      <Select
        label="Direction"
        options={["Long", "Short", "Both"]}
        value={r.long ? (r.short ? "Both" : "Long") : r.short ? "Short" : ""}
        set={(d) =>
          update({
            long: d === "Short" ? undefined : (r.long ?? {}),
            short: d === "Long" ? undefined : (r.short ?? {}),
          })
        }
      />
    </>
  );
}

function Direction({
  side,
  section,
  set,
}: {
  side: Side;
  section: number;
  set: (v: Side) => void;
}) {
  const names = useContext(Names);
  if (section === 2)
    return (
      <>
        <Expression
          label="Entry"
          condition
          x={side.entry}
          set={(entry) => set({ ...side, entry })}
        />
        <Expression
          label="Exit"
          condition
          x={side.exit}
          set={(exit) => set({ ...side, exit })}
        />
        <Instructions side={side} set={set} />
        <Select
          label="Re-entry"
          options={[
            "Require a fresh signal",
            "Next eligible candle",
            ...names.map((n) => "Yes/No · " + n),
          ]}
          value={
            typeof side.repeat === "object"
              ? "Yes/No · " + side.repeat.parameter
              : side.repeat
                ? "Next eligible candle"
                : "Require a fresh signal"
          }
          set={(v) =>
            set({
              ...side,
              repeat: v.startsWith("Yes/No · ")
                ? { parameter: v.slice("Yes/No · ".length) }
                : v === "Next eligible candle",
            })
          }
        />
      </>
    );
  if (section === 3)
    return (
      <Rows
        items={side.sizes}
        label="size"
        set={(sizes) => set({ ...side, sizes })}
        create={() => ({ method: "" })}
      >
        {(s, change) => (
          <>
            <When value={s.when} set={(when) => change({ ...s, when })} />
            <Select
              label="Sizing method"
              value={
                typeof s.method === "object"
                  ? "Choice · " + s.method.parameter
                  : s.method
              }
              options={[
                "Quantity",
                "Capital",
                "Equity %",
                "Available %",
                "Risk",
                "Skip",
                ...names.map((n) => "Choice · " + n),
              ]}
              set={(method) =>
                change({
                  method: method.startsWith("Choice · ")
                    ? { parameter: method.slice("Choice · ".length) }
                    : method,
                  when: s.when,
                })
              }
            />
            {s.method !== "Skip" && (
              <Amount
                label="Amount"
                value={s.amount}
                set={(amount) => change({ ...s, amount })}
              />
            )}
          </>
        )}
      </Rows>
    );
  return (
    <>
      <label>
        <input
          type="checkbox"
          checked={side.protectionEnabled !== false}
          onChange={(e) => set({
            ...side,
            protectionEnabled: e.target.checked ? undefined : false,
            protections: e.target.checked ? [{}] : [],
          })}
        />
        Enable linked protection
      </label>
      {side.protectionEnabled !== false && <Rows
      items={side.protections}
      label="protection"
      set={(protections) => set({ ...side, protections })}
      create={() => ({})}
    >
      {(s, change) => (
        <>
          <When value={s.when} set={(when) => change({ ...s, when })} />
          {(["stop", "target"] as const).map((key) => {
            const level = s[key];
            return (
              <fieldset key={key}>
                <legend>{key === "stop" ? "Stop-loss" : "Take-profit"}</legend>
                <Select
                  label="Basis"
                  value={level?.basis ?? "Disabled"}
                  options={[
                    "Disabled",
                    "Price",
                    "Points",
                    "Percent",
                    ...(key === "target" ? ["R"] : []),
                  ]}
                  set={(basis) =>
                    change({
                      ...s,
                      [key]:
                        basis === "Disabled"
                          ? undefined
                          : { basis, amount: { op: "" } },
                    })
                  }
                />
                {level && (
                  <Expression
                    label="Level"
                    x={level.amount}
                    set={(amount) =>
                      change({ ...s, [key]: { ...level, amount } })
                    }
                  />
                )}
              </fieldset>
            );
          })}
          <Rows
            label="stop adjustment"
            items={s.adjustments}
            create={() => ({ basis: "Points", amount: { op: "" } })}
            set={(adjustments) => change({ ...s, adjustments })}
          >
            {(a, edit) => (
              <>
                <Select
                  label="Trail from best price or lock points from entry"
                  options={["Points", "Percent", "Price", "Lock"]}
                  value={a.basis}
                  set={(basis) => edit({ ...a, basis })}
                />
                <Amount
                  label="Activate after favourable points"
                  value={a.activation}
                  set={(activation) => edit({ ...a, activation })}
                />
                <When value={a.when} set={(when) => edit({ ...a, when })} />
                <Expression
                  label="Amount or level"
                  x={a.amount}
                  set={(amount) => edit({ ...a, amount })}
                />
              </>
            )}
          </Rows>
        </>
      )}
    </Rows>}
    </>
  );
}

export function Section({
  section,
  d,
  set,
}: {
  section: number;
  d: Draft;
  set: (value: Draft) => void;
}) {
  const r = d.rules;
  function update(p: Partial<Rules>) {
    set({ ...d, rules: { ...r, ...p } });
  }
  if (section === 0)
    return (
      <>
        <Field
          label="Strategy name"
          value={d.name}
          set={(name) => set({ ...d, name })}
        />
        <Select
          label="Style"
          value={r.style}
          options={["Intraday", "Positional"]}
          set={(style) => update({ style })}
        />
        <Field
          label="Category"
          value={d.category}
          set={(category) => set({ ...d, category })}
        />
        <label>
          Description
          <textarea
            value={d.description}
            onChange={(e) => set({ ...d, description: e.target.value })}
          />
        </label>
      </>
    );
  if (section === 1) return (
    <Instruments r={r} update={update} template={d.execution_mode}
      setTemplate={(execution_mode, rule) => set({ ...d, execution_mode, rules: { ...r, rule } })} />
  );
  if (section < 5)
    return (
      <>
        {!r.long && !r.short && (
          <p>Choose a direction in Market and instruments.</p>
        )}
        {section === 2 ? (
          <p>
            Zero means the latest completed candle. One means the previous
            candle.
          </p>
        ) : (
          <p>First matching rule wins. Put the unconditional fallback last.</p>
        )}
        {(["long", "short"] as const).map(
          (key) =>
            r[key] && (
              <section key={key}>
                <h3>{key === "long" ? "Long" : "Short"}</h3>
                <Direction
                  section={section}
                  side={r[key]}
                  set={(s) => update({ [key]: s })}
                />
              </section>
            ),
        )}
        {section === 4 && (
          <>
            <h3>Strategy limits</h3>
            <Rows
              items={r.limits}
              label="limit"
              create={() => ({ measure: "", unit: "", response: "Block" })}
              set={(limits) => update({ limits })}
            >
              {(s, change) => (
                <>
                  <When value={s.when} set={(when) => change({ ...s, when })} />
                  <Select
                    label="Measure"
                    value={s.measure}
                    options={[
                      "Daily loss",
                      "Overall loss",
                      "Drawdown",
                      "Daily profit",
                      "Trades",
                      "Losses",
                      "Losing days",
                      "Risk per trade",
                      "Allocation",
                      "Minimum reward/risk",
                      "Profit retreat",
                    ]}
                    set={(measure) =>
                      change({ ...s, measure, activation: undefined })
                    }
                  />
                  <Select
                    label="Unit"
                    options={["Amount", "Percent", "Count", "Ratio"]}
                    value={s.unit}
                    set={(unit) => change({ ...s, unit })}
                  />
                  <Amount
                    label="Threshold"
                    value={s.threshold}
                    set={(threshold) => change({ ...s, threshold })}
                  />
                  {s.measure === "Profit retreat" && (
                    <Amount
                      label="Activation"
                      value={s.activation}
                      set={(activation) => change({ ...s, activation })}
                    />
                  )}
                  <Select
                    label="Response"
                    options={[
                      "Block",
                      "Close and suspend",
                      "Next session",
                      "Manual resume",
                      "Terminate",
                    ]}
                    value={s.response}
                    set={(response) => change({ ...s, response })}
                  />
                </>
              )}
            </Rows>
          </>
        )}
      </>
    );
  if (section === 5)
    return (
      <>
        <Rows
          items={r.schedules}
          label="schedule"
          create={() => ({ windows: [] })}
          set={(schedules) => update({ schedules })}
        >
          {(s, change) => (
            <>
              <When value={s.when} set={(when) => change({ ...s, when })} />
              <div className="actions">
                {"Mon Tue Wed Thu Fri Sat Sun".split(" ").map((day, i) => {
                  const days = s.weekdays ?? [0, 1, 2, 3, 4, 5, 6];
                  return (
                    <label key={day}>
                      <input
                        type="checkbox"
                        checked={days.includes(i)}
                        onChange={(e) =>
                          change({
                            ...s,
                            weekdays: e.target.checked
                              ? [...days, i]
                              : days.filter((n) => n !== i),
                          })
                        }
                      />
                      {day}
                    </label>
                  );
                })}
              </div>
              <Select
                label="Expiry days"
                value={s.expiry ?? "All"}
                options={["All", "Only", "Exclude"]}
                set={(expiry) => change({ ...s, expiry })}
              />
              <Rows
                label="window"
                items={s.windows}
                create={() => ({
                  start: { basis: "After open" },
                  end: { basis: "Before close" },
                })}
                set={(windows) => change({ ...s, windows })}
              >
                {(w, edit) => (
                  <div className="gridfields">
                    <Clock
                      label="Start"
                      value={w.start}
                      set={(start) => edit({ ...w, start })}
                    />
                    <Clock
                      label="End"
                      value={w.end}
                      set={(end) => edit({ ...w, end })}
                    />
                  </div>
                )}
              </Rows>
            </>
          )}
        </Rows>
        {(["cutoff", "leave"] as const).map((k) => (
          <div key={k}>
            <Clock
              label={k === "cutoff" ? "Entry cutoff" : "Session exit"}
              value={r[k]}
              set={(v) => update({ [k]: v })}
            />
            {r[k] && (
              <button onClick={() => update({ [k]: undefined })}>
                Clear {k}
              </button>
            )}
          </div>
        ))}
        {(["maxMinutes", "maxCandles", "maxSessions"] as const).map((k, i) => (
          <Amount
            key={k}
            label={
              "Maximum holding in " +
              ["minutes", "completed candles", "trading sessions"][i]
            }
            value={r[k]}
            set={(v) => update({ [k]: v })}
          />
        ))}
        <Amount
          label="Wait after exit in minutes"
          value={r.cooldown}
          set={(cooldown) => update({ cooldown })}
        />
        <Amount
          label="Wait after stop in minutes"
          value={r.stopCooldown}
          set={(stopCooldown) => update({ stopCooldown })}
        />
      </>
    );
  return (
    <Rows
      label="parameter"
      items={d.parameters}
      create={() => ({ name: "", kind: "Whole", default: "" })}
      set={(parameters) => set({ ...d, parameters })}
    >
      {(s, change) => (
        <>
          <Field
            label="Parameter name"
            value={s.name}
            set={(name) => change({ ...s, name })}
          />
          <Field
            label="Explanation"
            value={s.description}
            set={(description) => change({ ...s, description })}
          />
          <Select
            label="Type"
            options={[
              "Whole",
              "Decimal",
              "Percent",
              "Choice",
              "Yes/No",
              "Time",
            ]}
            value={s.kind}
            set={(kind) => change({ ...s, kind })}
          />
          <Field
            label="Default"
            value={s.default}
            set={(v) => change({ ...s, default: v })}
          />
          {(["minimum", "maximum", "step"] as const).map((k) => (
            <Field
              key={k}
              label={k}
              value={s[k]}
              set={(v) => change({ ...s, [k]: v || undefined })}
            />
          ))}
          <Field
            label="Must be less than parameter (optional)"
            value={s.below}
            set={(below) => change({ ...s, below })}
          />
          {s.kind === "Choice" && (
            <Field
              label="Choices, comma separated"
              value={s.choices?.join(",")}
              set={(v) => change({ ...s, choices: v.split(",") })}
            />
          )}
          <label>
            <input
              type="checkbox"
              checked={s.configurable ?? true}
              onChange={(e) => change({ ...s, configurable: e.target.checked })}
            />{" "}
            Allow activity overrides
          </label>
          <label>
            <input
              type="checkbox"
              checked={!!s.optimize}
              onChange={(e) => change({ ...s, optimize: e.target.checked })}
            />{" "}
            Allow optimization
          </label>
          {s.optimize && (
            <Field
              label="Candidates, comma separated"
              value={s.candidates?.join(",")}
              set={(v) => change({ ...s, candidates: v ? v.split(",") : [] })}
            />
          )}
        </>
      )}
    </Rows>
  );
}
