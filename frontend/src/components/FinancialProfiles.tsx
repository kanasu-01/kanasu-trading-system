import { useEffect, useState } from "react";
import { read, write, type Snapshot } from "@/app/workspace";
import "./financialProfiles.css";

type Rule = {
  component: string;
  basis: string;
  rate: string;
  cap?: string;
  minimum?: string;
  increment: string;
  taxable?: string[];
};
type Schedule = {
  source: string;
  exchange: string;
  segment: string;
  product: string;
  side: string;
  effective_from: string;
  effective_until?: string;
  rules: Rule[];
};
export type Profile = {
  name: string;
  mode: string;
  schedules: Schedule[];
};
type Library = { profiles: Profile[] };
const verified = { name: "Verified history", mode: "Verified", schedules: [] };
const zero = { name: "Theoretical", mode: "Zero", schedules: [] };
const components = [
  "Brokerage",
  "STT",
  "CTT",
  "Exchange charges",
  "SEBI turnover",
  "GST",
  "Stamp duty",
  "Depository",
  "Clearing",
  "Settlement",
  "Other levy",
];
const blankRule = (): Rule => ({
  component: "Brokerage",
  basis: "order",
  rate: "",
  increment: "0.01",
});
const blankSchedule = (): Schedule => ({
  source: "",
  exchange: "NSE",
  segment: "EQ",
  product: "Delivery",
  side: "BUY",
  effective_from: "",
  rules: [blankRule()],
});
function useProfiles() {
  const [saved, setSaved] = useState<Snapshot<Library>>();
  const [message, report] = useState("");
  useEffect(() => {
    let live = true;
    read<Library>("charges").then(
      (value) => {
        if (live) setSaved(value);
      },
      () => {
        if (live) report("Cannot load charge profiles. Reopen to retry.");
      },
    );
    return () => {
      live = false;
    };
  }, []);
  return {
    saved,
    setSaved,
    message,
    report,
    profiles: saved?.values?.profiles ?? [],
  };
}
function Summary({ profile }: { profile: Profile }) {
  return (
    <div className="charge-summary">
      {profile.mode === "Verified" ? (
        <p>
          Uses dated market records. Missing coverage blocks affected entries.
        </p>
      ) : (
        <p>
          {profile.mode} · Exploratory research only. Slippage applies
          separately.
        </p>
      )}
      {profile.schedules.map((s, i) => (
        <details key={i}>
          <summary>
            {s.exchange} · {s.segment} · {s.product} · {s.side} ·{" "}
            {s.effective_from} until {s.effective_until || "open ended"}
          </summary>
          <p>{s.source}</p>
          {s.rules.map((r) => (
            <p key={r.component}>
              {r.component} · {r.rate} × {r.basis.replaceAll("_", " ")}{" "}
              {r.minimum && " · minimum ₹" + r.minimum}
              {r.cap && " · cap ₹" + r.cap} · rounding ₹{r.increment}{" "}
              {r.taxable?.join(", ")}
            </p>
          ))}
        </details>
      ))}
    </div>
  );
}
export function ProfileChoice({
  value,
  set,
}: {
  value?: Profile;
  set: (p?: Profile) => void;
}) {
  const { profiles, message } = useProfiles();
  const choices = [verified, zero, ...profiles];
  const index = choices.findIndex(
    (p) => JSON.stringify(p) === JSON.stringify(value),
  );
  if (value && index < 0) choices.push(value);
  return (
    <div className="financial-profiles">
      <label>
        Transaction charges
        <select
          value={value ? String(index < 0 ? choices.length - 1 : index) : ""}
          onChange={(e) =>
            set(
              e.target.value === ""
                ? undefined
                : choices[Number(e.target.value)],
            )
          }
        >
          <option value="">Original simplified model</option>
          {choices.map((p, i) => (
            <option key={i} value={i}>
              {p.name} · {p.mode}
              {i >= 2 ? " · #" + (i - 1) : ""}
            </option>
          ))}
        </select>
      </label>
      {value ? (
        <Summary profile={value} />
      ) : (
        <p>
          Simulated brokerage 0.03% up to ₹20 per order plus 0.05% tax on
          turnover. Historical coverage unverified.
        </p>
      )}
      {message && <p role="status">{message}</p>}
    </div>
  );
}
export function FinancialProfiles() {
  const { saved, setSaved, message, report, profiles } = useProfiles();
  const [name, setName] = useState("");
  const [mode, setMode] = useState("Estimated");
  const [schedule, edit] = useState<Schedule>(blankSchedule);
  const [rows, setRows] = useState<Schedule[]>([]);
  const [busy, wait] = useState(false);
  function patch(change: Partial<Schedule>) {
    edit({ ...schedule, ...change });
  }
  function rule(i: number, change: Partial<Rule>) {
    patch({
      rules: schedule.rules.map((r, n) => (i === n ? { ...r, ...change } : r)),
    });
  }
  async function save() {
    if (!saved || busy) return;
    wait(true);
    try {
      const result = await write("charges", saved.version, {
        profiles: [...profiles, { name, mode, schedules: [...rows, schedule] }],
      });
      setSaved(result);
      setRows([]);
      edit(blankSchedule());
      setName("");
      report("Profile version saved. Select it in Backtesting.");
    } catch {
      report(
        "Could not save. Check rates, dates, source and profile version. Reopen if changed elsewhere.",
      );
    } finally {
      wait(false);
    }
  }
  return (
    <section className="financial-profiles">
      <h2>Brokerage and charges</h2>
      <p>
        Verified historical rates come from dated market records. Save a
        separate profile for research assumptions.
      </p>
      {profiles.map((p, i) => (
        <details key={i}>
          <summary>
            #{i + 1} · {p.name} · {p.mode}
          </summary>
          <Summary profile={p} />
          <button
            type="button"
            onClick={() => {
              setName(p.name);
              setMode(p.mode);
              setRows(p.schedules.slice(0, -1));
              edit(p.schedules.at(-1) ?? blankSchedule());
            }}
          >
            Use as new version
          </button>
        </details>
      ))}
      <details>
        <summary>New research profile</summary>
        <fieldset disabled={!saved || busy}>
          <div className="charge-fields">
            <label>
              Profile name
              <input
                maxLength={80}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <label>
              Research basis
              <select value={mode} onChange={(e) => setMode(e.target.value)}>
                <option>Estimated</option>
                <option>Specified</option>
              </select>
            </label>
          </div>
          {rows.map((s, i) => (
            <p key={i}>
              {s.exchange} · {s.side} · {s.effective_from}{" "}
              <button
                type="button"
                onClick={() => {
                  setRows(rows.filter((_, n) => n !== i));
                }}
              >
                Remove schedule {i + 1}
              </button>
            </p>
          ))}
          <p>
            Enter separate buy and sell schedules. The end date is excluded.
            Supply the source or basis for each estimate.
          </p>
          <div className="charge-fields">
            <label>
              Source or basis
              <input
                value={schedule.source}
                onChange={(e) => patch({ source: e.target.value })}
              />
            </label>
            <label>
              Exchange
              <select
                value={schedule.exchange}
                onChange={(e) => patch({ exchange: e.target.value })}
              >
                <option>NSE</option>
                <option>BSE</option>
              </select>
            </label>
            <label>
              Segment
              <input
                value={schedule.segment}
                onChange={(e) => patch({ segment: e.target.value })}
              />
            </label>
            <label>
              Product
              <select
                value={schedule.product}
                onChange={(e) => patch({ product: e.target.value })}
              >
                <option>Delivery</option>
                <option>Intraday</option>
              </select>
            </label>
            <label>
              Side
              <select
                value={schedule.side}
                onChange={(e) => patch({ side: e.target.value })}
              >
                <option>BUY</option>
                <option>SELL</option>
              </select>
            </label>
            <label>
              Effective from
              <input
                type="date"
                value={schedule.effective_from}
                onChange={(e) => patch({ effective_from: e.target.value })}
              />
            </label>
            <label>
              Until (optional)
              <input
                type="date"
                value={schedule.effective_until ?? ""}
                onChange={(e) =>
                  patch({ effective_until: e.target.value || undefined })
                }
              />
            </label>
          </div>
          <p>
            Use decimal rates, for example 0.001 for 0.1%. Use rupees for a
            fixed charge per order or unit.
          </p>
          {schedule.rules.map((r, i) => (
            <fieldset key={i}>
              <legend>Charge {i + 1}</legend>
              <div className="charge-fields">
                <label>
                  Component
                  <select
                    value={r.component}
                    onChange={(e) => rule(i, { component: e.target.value })}
                  >
                    {components.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Charging basis
                  <select
                    value={r.basis}
                    onChange={(e) =>
                      rule(i, { basis: e.target.value, taxable: [] })
                    }
                  >
                    <option value="order">Per order</option>
                    <option value="daily">
                      Once per instrument, side and day
                    </option>
                    <option value="value">Turnover</option>
                    <option value="quantity">Per unit</option>
                    {i > 0 && (
                      <option value="prior_charges">Previous charges</option>
                    )}
                  </select>
                </label>
                {r.basis === "prior_charges" && (
                  <label>
                    Taxable components (all previous by default)
                    <select
                      multiple
                      value={r.taxable ?? []}
                      onChange={(e) =>
                        rule(i, {
                          taxable: Array.from(
                            e.target.selectedOptions,
                            (o) => o.value,
                          ),
                        })
                      }
                    >
                      {schedule.rules.slice(0, i).map((v, n) => (
                        <option key={n}>{v.component}</option>
                      ))}
                    </select>
                  </label>
                )}
                <label>
                  Rate or amount
                  <input
                    inputMode="decimal"
                    value={r.rate}
                    onChange={(e) => rule(i, { rate: e.target.value })}
                  />
                </label>
                <label>
                  Minimum ₹ (optional)
                  <input
                    inputMode="decimal"
                    value={r.minimum ?? ""}
                    onChange={(e) =>
                      rule(i, { minimum: e.target.value || undefined })
                    }
                  />
                </label>
                <label>
                  Cap ₹ (optional)
                  <input
                    inputMode="decimal"
                    value={r.cap ?? ""}
                    onChange={(e) =>
                      rule(i, { cap: e.target.value || undefined })
                    }
                  />
                </label>
                <label>
                  Rounding ₹
                  <input
                    inputMode="decimal"
                    value={r.increment}
                    onChange={(e) => rule(i, { increment: e.target.value })}
                  />
                </label>
              </div>
              {i > 0 && (
                <button
                  type="button"
                  onClick={() =>
                    patch({ rules: schedule.rules.filter((_, n) => n !== i) })
                  }
                >
                  Remove charge
                </button>
              )}
            </fieldset>
          ))}
          <div className="actions">
            <button
              type="button"
              onClick={() => patch({ rules: [...schedule.rules, blankRule()] })}
            >
              Add charge
            </button>
            <button
              type="button"
              onClick={() => {
                setRows([...rows, schedule]);
                patch({ side: schedule.side === "BUY" ? "SELL" : "BUY" });
              }}
            >
              Keep schedule and copy to opposite side
            </button>
            <button type="button" onClick={save}>
              Save profile version
            </button>
          </div>
        </fieldset>
      </details>
      {message && <p role="status">{message}</p>}
    </section>
  );
}
