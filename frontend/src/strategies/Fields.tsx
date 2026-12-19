import { useContext, type ReactNode } from "react";
import { Names, type Num, type Expr } from "./model";
import { catalogue as studies } from "@/chart/model";
export function Select({
  label,
  value,
  options,
  set,
}: {
  label: string;
  value?: string;
  options: readonly string[];
  set: (s: string) => void;
}) {
  return (
    <label>
      {label}
      <select value={value || ""} onChange={(e) => set(e.target.value)}>
        <option disabled value="">
          Choose…
        </option>
        {options.map((o) => (
          <option key={o}>{o}</option>
        ))}
      </select>
    </label>
  );
}
export function Field({
  label,
  value,
  set,
}: {
  label: string;
  value?: string | number;
  set: (s: string) => void;
}) {
  return (
    <label>
      {label}
      <input value={value ?? ""} onChange={(e) => set(e.target.value)} />
    </label>
  );
}
export function Amount({
  label,
  value,
  set,
}: {
  label: string;
  value?: Num;
  set: (v: Num | undefined) => void;
}) {
  const names = useContext(Names);
  const p = typeof value === "object" ? value?.parameter : undefined;
  return (
    <div className="pair">
      {!p && (
        <label>
          {label}
          <input
            type="number"
            step="any"
            value={typeof value === "number" ? value : ""}
            onChange={(e) =>
              set(e.target.value === "" ? undefined : e.target.valueAsNumber)
            }
          />
        </label>
      )}
      {(names.length > 0 || p) && (
        <Select
          label={p ? label + " parameter" : "Source for " + label}
          value={p ?? "Direct value"}
          options={["Direct value", ...new Set([...names, ...(p ? [p] : [])])]}
          set={(x) => set(x === "Direct value" ? undefined : { parameter: x })}
        />
      )}
    </div>
  );
}
export function Rows<T>({
  items = [],
  label,
  create,
  set,
  children,
}: {
  items?: T[];
  label: string;
  create: () => NoInfer<T>;
  set: (x: T[]) => void;
  children: (value: T, update: (v: T) => void) => ReactNode;
}) {
  function move(a: number, b: number) {
    const next = [...items];
    [next[a], next[b]] = [next[b], next[a]];
    set(next);
  }
  return (
    <div>
      {items.map((v, i) => (
        <fieldset key={i}>
          <legend>
            {label} {i + 1}
          </legend>
          {children(v, (next) =>
            set(items.map((x, j) => (i === j ? next : x))),
          )}
          <div className="actions">
            <button disabled={!i} onClick={() => move(i, i - 1)}>
              Move up
            </button>
            <button
              disabled={i === items.length - 1}
              onClick={() => move(i, i + 1)}
            >
              Move down
            </button>
            <button onClick={() => set(items.filter((_, j) => j !== i))}>
              Remove {label}
            </button>
          </div>
        </fieldset>
      ))}
      <button onClick={() => set([...items, create()])}>Add {label}</button>
    </div>
  );
}
const comparisons = [
  ">",
  "<",
  ">=",
  "<=",
  "=",
  "!=",
  "crosses above",
  "crosses below",
];
const calculations = ["+", "-", "*", "/"];
const markets = ["open", "high", "low", "close", "volume", "interest"];
const context = [
  "available",
  "equity",
  "entry",
  "rewardRisk",
  "dailyProfit",
  "drawdown",
  "trades",
  "losses",
  "losingDays",
  "minutesOpen",
  "minutesLeft",
  "heldBars",
];
const title = (k: string) => (studies[k] ? k + " · " + studies[k][0] : k);
export function Expression({
  label,
  x,
  set,
  condition = false,
}: {
  label: string;
  x?: Expr;
  set: (e: Expr) => void;
  condition?: boolean;
}) {
  const op = x?.op || "",
    group = ["All", "Any"].includes(op),
    look = ["highest", "lowest"].includes(op),
    study = x?.study,
    outputs = study && studies[study.name]?.[3];
  function child(i: number, name: string) {
    return (
      <Expression
        label={name}
        x={x?.args?.[i]}
        set={(e) => {
          const args = [...(x?.args ?? [{ op: "" }, { op: "" }])];
          args[i] = e;
          set({ op, args });
        }}
      />
    );
  }
  return (
    <fieldset>
      <legend>{label}</legend>
      <Select
        label={condition ? "Comparison or group" : "Value"}
        options={
          condition
            ? [...comparisons, "All", "Any"]
            : [
                ...markets,
                "number",
                ...Object.keys(studies).map(title),
                "highest",
                "lowest",
                ...calculations,
                ...context,
              ]
        }
        value={study ? title(study.name) : op}
        set={(o) => {
          const k = Object.keys(studies).find((k) => title(k) === o);
          set(
            k
              ? { op: "indicator", study: { name: k, params: studies[k][1] } }
              : { op: o },
          );
        }}
      />
      {group ? (
        <Rows
          items={x?.args}
          label="condition"
          create={() => ({ op: "" })}
          set={(args) => set({ op, args })}
        >
          {(a, update) => (
            <Expression
              label={op === "All" ? "All required" : "Any sufficient"}
              x={a}
              set={update}
              condition
            />
          )}
        </Rows>
      ) : comparisons.includes(op) || calculations.includes(op) ? (
        <div className="gridfields">
          {child(0, "Left")}
          {child(1, "Right")}
        </div>
      ) : look ? (
        <>
          <Amount
            label="Length"
            value={x?.length}
            set={(length) => set({ ...x, op, length })}
          />
          <Expression
            label="Lookback value"
            x={x?.args?.[0]}
            set={(a) => set({ ...x, op, args: [a] })}
          />
        </>
      ) : op === "number" ? (
        <Amount
          label="Number"
          value={x?.value}
          set={(value) => set({ op, value })}
        />
      ) : null}
      {study && (
        <>
          {study.params.map((value, i) => (
            <Amount
              key={i}
              label={studies[study.name]?.[2][i] ?? "Period"}
              value={value}
              set={(n) =>
                set({
                  ...x,
                  op,
                  study: {
                    ...study,
                    params: study.params.map((v, j) =>
                      i === j ? (n ?? 0) : v,
                    ),
                  },
                })
              }
            />
          ))}
          {["SMA", "EMA", "RSI", "MACD", "Bollinger"].includes(study.name) && (
            <Select
              label="Price"
              value={study.source ?? "close"}
              options={markets.slice(0, 4)}
              set={(source) => set({ ...x, op, study: { ...study, source } })}
            />
          )}
          {outputs && (
            <Select
              label="Output"
              options={outputs}
              value={outputs[x?.output ?? 0]}
              set={(v) => set({ ...x, op, output: outputs.indexOf(v) })}
            />
          )}
        </>
      )}
      {(look || markets.includes(op) || study) && (
        <Amount
          label="Candles ago"
          value={x?.offset ?? 0}
          set={(offset) => set({ ...x, op, offset })}
        />
      )}
    </fieldset>
  );
}
export function When({
  value,
  set,
}: {
  value?: Expr;
  set: (v: Expr | undefined) => void;
}) {
  return (
    <>
      <label>
        <input
          type="checkbox"
          checked={!!value}
          onChange={(e) => set(e.target.checked ? { op: "" } : undefined)}
        />{" "}
        Conditional
      </label>
      {value && <Expression condition label="When" x={value} set={set} />}
    </>
  );
}
