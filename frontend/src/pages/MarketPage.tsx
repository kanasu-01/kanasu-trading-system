import { CandleChart } from "@/components/CandleChart";
import { CollectionPanel, type PlanHandle } from "@/components/CollectionPanel";
import { HistoryPanel } from "@/components/HistoryPanel";
import { SessionContext } from "@/auth/session";
import { Dialog } from "@/auth/Dialogs";
import { useEffect, useState, useRef, useContext } from "react";
import { Link, useBlocker, useLocation } from "react-router-dom";
import { AppLayout } from "@/app/AppLayout";
import { apiRequest } from "@/api/apiClient";
import { marketTime } from "@/lib/display";
import {
  MarketSearch,
  Options,
  type Catalogue,
} from "@/components/MarketSearch";

import { Facts } from "@/components/MarketEvidence";
import { local, stamp, useMarket } from "@/components/useMarket";
const intervals = ["1m", "3m", "5m", "10m", "15m", "30m", "1h", "1d"];
const indices = ["NIFTY 50", "NIFTY BANK", "SENSEX"];
type Rule = {
  kind: string;
  expiry: string;
  underlying: string;
  side?: string;
  money?: string;
  steps?: number;
  strike?: string;
  date_of_expiry?: string;
  timing: string;
};
export type Selection = {
  signal: string;
  execution?: string;
  at: string;
  through?: string;
  warmup?: string;
  relative?: string;
  minutes?: number;
  weekday?: string;
  expiry_day?: boolean;
  strategy: string;
  chart: string;
  resolution: string;
  activity: string;
  rule?: Rule;
  group?: string;
  revision?: number;
  index?: string;
};
type Draft = {
  key: string;
  name: string;
  version: number;
  members: string[];
  selection?: Selection;
  deleted?: boolean;
};
export type Saved = {
  restriction?: string;
  revision: number;
  request: Draft;
  catalogue: number;
  saved: string;
  preview: unknown;
};
export type Book = Catalogue & { records: Saved[] };
const fresh = (group = false): Draft => ({
  key: crypto.randomUUID(),
  name: "",
  version: 0,
  members: [],
  selection: group
    ? undefined
    : {
        at: "",
        signal: "",
        strategy: "5m",
        chart: "5m",
        resolution: "5m",
        activity: "Backtesting",
      },
});
const future = ["Near month", "Next month", "Far month", "Fixed"];
const options = [
  "Nearest",
  "Current weekly",
  "Next weekly",
  "Current monthly",
  "Next monthly",
  "Fixed",
];
function input(method: string, body: unknown) {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(15000),
  };
}
export function MarketPage() {
  const location = useLocation();
  const [chart, showChart] = useState(false);
  const [draft, set] = useState(() => fresh());
  const [dirty, mark] = useState(false);
  const [historical, history] = useState(false);
  const [asOf, date] = useState("");
  const [revision, refresh] = useState(0);
  const [note, notify] = useState("");
  const [busy, wait] = useState(false);
  const [result, show] = useState<unknown>();
  const [pending, ask] = useState<Draft>();
  const [archives, archivesOpen] = useState(false);
  const session = useContext(SessionContext);
  const [leaving, exit] = useState(false);
  const [planDirty, planMark] = useState(false);
  const plan = useRef<PlanHandle>(null);
  const edited = dirty || planDirty;
  const blocker = useBlocker(edited);
  const { data, status } = useMarket<Book>(
    "/market?" +
      new URLSearchParams({
        historical: String(historical),
        ...(asOf ? { at: stamp(asOf)! } : {}),
      }),
    revision,
  );
  const current =
    data?.records.filter(
      (r, i, rows) =>
        i === rows.findIndex((v) => r.request.key === v.request.key) &&
        !r.request.deleted,
    ) ?? [];
  const groups = current.filter((r) => r.request.members.length);
  const s = draft.selection;
  const r = s?.rule;
  const seq = useRef(0);
  useEffect(() => {
    if (!edited) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [edited]);
  function change(next: Draft, edited = true) {
    seq.current++;
    set(next);
    mark(edited);
    show(undefined);
    notify("");
  }
  function load(next: Draft) {
    change(next, false);
    ask(undefined);
    if (next.version) {
      date(local(next.selection?.at));
      history(true);
    }
  }
  function open(next: Draft) {
    if (dirty) ask(next);
    else load(next);
  }
  function choose(part: Partial<Selection>) {
    if (s) change({ ...draft, selection: { ...s, ...part } });
  }
  function rule(part: Partial<Rule>) {
    if (r) choose({ rule: { ...r, ...part } });
  }
  function member(key: string) {
    change({
      ...draft,
      members: draft.members.includes(key)
        ? draft.members.filter((k) => k !== key)
        : [...draft.members, key],
    });
  }
  async function check() {
    const id = ++seq.current;
    notify("Checking selected dates and roles…");
    show(undefined);
    try {
      const value = await apiRequest(
        "/market/preview",
        input("POST", s),
        "Check selections and retry.",
      );
      if (seq.current === id) {
        show(value);
        notify("Checked against the latest release. Start checks still apply.");
      }
    } catch (error) {
      if (seq.current === id)
        notify(
          (error as Error).message + " Review the listing, dates and interval.",
        );
    }
  }
  async function save(deleted = false, copy = false) {
    if (busy) return false;
    if (
      !draft.name.trim() ||
      (!s && !draft.members.length) ||
      (s && (!s.signal || !s.at || (!s.execution && !r)))
    ) {
      notify(
        "Enter a name and choose group members or both roles and a selection time.",
      );
      return false;
    }
    wait(true);
    const request = copy
      ? {
          ...draft,
          key: crypto.randomUUID(),
          version: 0,
          name: draft.name + " copy",
        }
      : { ...draft, deleted };
    if (copy) change(request);
    try {
      const saved = await apiRequest<Saved>(
        "/market",
        input("PUT", request),
        "Save failed. Keep edits and retry.",
      );
      change(
        deleted ? fresh() : { ...saved.request, version: saved.revision },
        false,
      );
      refresh((n) => n + 1);
      notify(
        deleted
          ? "Deleted. Prior revisions remain available for review."
          : "Saved revision " + saved.revision + ".",
      );
      show(deleted ? undefined : (saved.preview ?? saved.restriction));
      return true;
    } catch (e) {
      notify(
        (e as Error).message +
          " Edits kept. Check the dates and rule, or refresh to review saved revisions.",
      );
      return false;
    } finally {
      wait(false);
    }
  }
  async function leave(keep: boolean) {
    if (keep && planDirty && !(await plan.current?.save())) {
      stay();
      notify("Review collection settings before leaving.");
      return;
    }
    if (!keep && planDirty) plan.current?.discard();
    if (keep && dirty && !(await save())) return;
    if (leaving) {
      exit(false);
      session?.logout();
      return;
    }
    if (pending) load(pending);
    else if (blocker.state === "blocked") blocker.proceed();
  }
  function stay() {
    ask(undefined);
    exit(false);
    blocker.reset?.();
  }
  const guard = leaving || !!pending || blocker.state === "blocked";
  return (
    <SessionContext.Provider
      value={
        session && edited ? { ...session, logout: () => exit(true) } : session
      }
    >
      <AppLayout>
        <main className="market workspace-page">
          <p className="eyebrow">India · NSE and BSE</p>
          <h1>Market Data</h1>
          <p>
            Find a listing, check prices and prepare historical data. Research
            starts separately.
          </p>
          <section id="instrument-chart">
            <details onToggle={(e) => showChart(e.currentTarget.open)}>
              <summary>Instrument chart and indicators</summary>
              {chart && <CandleChart mode="Market" />}
            </details>
          </section>
          <CollectionPanel
            indianMarkets={!!location.state?.indianMarkets}
            book={data}
            groups={groups}
            mark={planMark}
            ref={plan}
          />
          <HistoryPanel refreshBook={() => refresh((n) => n + 1)} />
          <fieldset disabled={busy} inert={guard}>
            <div className="split">
              <section>
                <h2>Instrument register</h2>
                <Link to="/control-panel">Open Instrument Master</Link>
                <div className="fields">
                  <label>
                    Browse at · IST
                    <input
                      type="datetime-local"
                      value={asOf}
                      onChange={(e) => date(e.target.value)}
                    />
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={historical}
                      onChange={(e) => history(e.target.checked)}
                    />{" "}
                    Include historical listings
                  </label>
                </div>
                {data?.version ? (
                  <p>
                    {data.source} · Release {data.version} · Verified{" "}
                    {marketTime(data.verified)}
                  </p>
                ) : null}
                {data?.check && (
                  <p>
                    {data.check.state} · {marketTime(data.check.checked)}
                  </p>
                )}
                <MarketSearch
                  book={data}
                  status={status}
                  action={(item) =>
                    s ? (
                      <>
                        <button onClick={() => choose({ signal: item.id })}>
                          Use as signal
                        </button>
                        {r ? (
                          <button
                            disabled={!["Index", "Equity"].includes(item.kind)}
                            onClick={() => rule({ underlying: item.id })}
                          >
                            Use as underlying
                          </button>
                        ) : (
                          <button
                            disabled={item.kind === "Index"}
                            onClick={() => choose({ execution: item.id })}
                          >
                            Use for execution
                          </button>
                        )}
                      </>
                    ) : (
                      <button
                        aria-pressed={draft.members.includes(item.id)}
                        onClick={() => member(item.id)}
                      >
                        {draft.members.includes(item.id)
                          ? "Remove member"
                          : "Add member"}
                      </button>
                    )
                  }
                />
              </section>
              <section>
                <h2>
                  {s ? "Prepare a selection" : "Fixed group"}{" "}
                  {draft.version > 0 ? "· Revision " + draft.version : ""}
                </h2>
                <div className="tools">
                  <button onClick={() => open(fresh())}>New selection</button>
                  <button onClick={() => open(fresh(true))}>New group</button>
                </div>
                <label>
                  {s ? "Selection" : "Group"} name
                  <input
                    maxLength={180}
                    value={draft.name}
                    onChange={(e) => change({ ...draft, name: e.target.value })}
                  />
                </label>
                {s ? (
                  <>
                    <div className="fields">
                      <Options
                        name="Activity"
                        values={["Backtesting", "WFA", "Paper Trading"]}
                        current={s.activity}
                        onChange={(activity) => choose({ activity })}
                      />
                      <Options
                        name="Execution choice"
                        values={["Fixed instrument", "Future", "Option"]}
                        current={r?.kind ?? "Fixed instrument"}
                        onChange={(kind) =>
                          choose({
                            execution: undefined,
                            rule:
                              kind === "Fixed instrument"
                                ? undefined
                                : {
                                    kind,
                                    underlying: "",
                                    timing: "Entry",
                                    expiry:
                                      kind === "Future"
                                        ? future[0]
                                        : options[0],
                                    ...(kind === "Option"
                                      ? { money: "ATM", side: "Call" }
                                      : {}),
                                  },
                          })
                        }
                      />
                    </div>
                    <div className="tools">
                      Signal · {s.signal || "Choose a listing"}{" "}
                      {s.signal && (
                        <button onClick={() => choose({ signal: "" })}>
                          Remove signal
                        </button>
                      )}
                    </div>
                    {r ? (
                      <>
                        <div className="tools">
                          Underlying ·{" "}
                          {r.underlying || "Choose a stock or index"}
                          {r.underlying && (
                            <button onClick={() => rule({ underlying: "" })}>
                              Remove underlying
                            </button>
                          )}
                        </div>
                        <p>
                          Execution uses the resolved contract. Relative strikes
                          use the underlying spot price.
                        </p>
                        <div className="fields">
                          <Options
                            name="Resolve at"
                            values={["Entry", "Session time"]}
                            current={r.timing}
                            onChange={(timing) => rule({ timing })}
                          />
                          <Options
                            name="Expiry rule"
                            values={r.kind === "Future" ? future : options}
                            current={r.expiry}
                            onChange={(expiry) =>
                              rule({ expiry, date_of_expiry: undefined })
                            }
                          />
                          {r.expiry === "Fixed" && (
                            <label>
                              Expiry date
                              <input
                                type="date"
                                value={r.date_of_expiry ?? ""}
                                onChange={(e) =>
                                  rule({ date_of_expiry: e.target.value })
                                }
                              />
                            </label>
                          )}
                          {r.kind === "Option" && (
                            <>
                              <Options
                                name="Option side"
                                values={["Call", "Put"]}
                                current={r.side!}
                                onChange={(side) => rule({ side })}
                              />
                              <Options
                                name="Strike rule"
                                values={["Fixed", "ATM", "ITM", "OTM"]}
                                current={r.money!}
                                onChange={(money) =>
                                  rule({
                                    money,
                                    steps: ["ITM", "OTM"].includes(money)
                                      ? 1
                                      : 0,
                                    strike: undefined,
                                  })
                                }
                              />
                              {r.money === "Fixed" && (
                                <label>
                                  Strike
                                  <input
                                    type="number"
                                    min="0"
                                    step="any"
                                    value={r.strike ?? ""}
                                    onChange={(e) =>
                                      rule({ strike: e.target.value })
                                    }
                                  />
                                </label>
                              )}
                              {!!r.money &&
                                ["ITM", "OTM"].includes(r.money) && (
                                  <label>
                                    Listed steps
                                    <input
                                      type="number"
                                      min={1}
                                      value={r.steps}
                                      onChange={(e) =>
                                        rule({ steps: Number(e.target.value) })
                                      }
                                    />
                                  </label>
                                )}
                            </>
                          )}
                        </div>
                      </>
                    ) : (
                      <div className="tools">
                        Execution · {s.execution || "Choose a listing"}{" "}
                        {s.execution && (
                          <button
                            onClick={() => choose({ execution: undefined })}
                          >
                            Remove execution
                          </button>
                        )}
                      </div>
                    )}
                    <div className="fields">
                      <label>
                        {r?.timing === "Session time"
                          ? "Session time"
                          : "Selection time"}{" "}
                        · IST
                        <input
                          type="datetime-local"
                          value={local(s.at)}
                          onChange={(e) =>
                            choose({ at: stamp(e.target.value) ?? "" })
                          }
                        />
                      </label>
                      <Options
                        name="Session schedule"
                        values={["Fixed IST", "After open", "Before close"]}
                        current={s.relative ?? "Fixed IST"}
                        onChange={(v) =>
                          choose({
                            relative: v === "Fixed IST" ? undefined : v,
                            minutes: 0,
                          })
                        }
                      />
                      {s.relative && (
                        <label>
                          Minutes
                          <input
                            type="number"
                            min="0"
                            max="1439"
                            value={s.minutes}
                            onChange={(e) =>
                              choose({ minutes: Number(e.target.value) })
                            }
                          />
                        </label>
                      )}
                      <Options
                        name="Eligible day"
                        current={s.weekday ?? ""}
                        values={[
                          "",
                          "Monday",
                          "Tuesday",
                          "Wednesday",
                          "Thursday",
                          "Friday",
                          "Saturday",
                          "Sunday",
                        ]}
                        onChange={(v) => choose({ weekday: v || undefined })}
                      />
                      <label>
                        <input
                          type="checkbox"
                          checked={s.expiry_day ?? false}
                          onChange={(e) =>
                            choose({ expiry_day: e.target.checked })
                          }
                        />{" "}
                        Actual expiry day only
                      </label>
                      {s.activity !== "Paper Trading" && (
                        <label>
                          Until · IST
                          <input
                            type="datetime-local"
                            value={local(s.through)}
                            onChange={(e) =>
                              choose({ through: stamp(e.target.value) })
                            }
                          />
                        </label>
                      )}
                      <label>
                        Warm-up from · IST
                        <input
                          type="datetime-local"
                          value={local(s.warmup)}
                          onChange={(e) =>
                            choose({ warmup: stamp(e.target.value) })
                          }
                        />
                      </label>
                      {(["strategy", "resolution", "chart"] as const).map(
                        (k) => (
                          <Options
                            key={k}
                            name={
                              k === "resolution"
                                ? "Execution detail"
                                : k + " interval"
                            }
                            values={intervals}
                            current={s[k]}
                            onChange={(v) => choose({ [k]: v })}
                          />
                        ),
                      )}
                      <label>
                        Membership
                        <select
                          value={s.group ?? s.index ?? ""}
                          onChange={(e) => {
                            const key = e.target.value;
                            const g = groups.find((v) => v.request.key === key);
                            choose({
                              group: g?.request.key,
                              revision: g?.revision,
                              index: indices.includes(key) ? key : undefined,
                            });
                          }}
                        >
                          <option value="">Individual</option>
                          {indices.map((i) => (
                            <option key={i} value={i}>
                              {i} · Historical
                            </option>
                          ))}
                          {groups
                            .filter(
                              (g) =>
                                g.request.key !== s.group ||
                                g.revision === s.revision,
                            )
                            .map((g) => (
                              <option key={g.request.key} value={g.request.key}>
                                {g.request.name} · Fixed {g.revision}
                              </option>
                            ))}
                          {s.group &&
                            !groups.some(
                              (g) =>
                                g.request.key === s.group &&
                                g.revision === s.revision,
                            ) && (
                              <option value={s.group}>Archived group</option>
                            )}
                        </select>
                      </label>
                    </div>
                    {s.group && (
                      <p>
                        Fixed group · Revision {s.revision}. A present-day list
                        may bias past research.{" "}
                        {data?.records
                          .find(
                            (g) =>
                              g.request.key === s.group &&
                              g.revision === s.revision,
                          )
                          ?.request.members.join(", ")}
                      </p>
                    )}
                    {s.activity === "Paper Trading" && (
                      <p>
                        Current listing and session are checked at server time.
                        Live eligibility and access are checked again at start.
                      </p>
                    )}
                    <div className="tools">
                      <button
                        onClick={() =>
                          choose({
                            at:
                              stamp(asOf) ||
                              stamp(local(new Date().toISOString()))!,
                          })
                        }
                      >
                        Use browsing time
                      </button>
                      <button onClick={() => void check()}>
                        Check selection
                      </button>
                    </div>
                  </>
                ) : (
                  <>
                    <p>
                      A fixed selection preserves the chosen identities. It does
                      not track index changes.
                    </p>
                    {draft.members.map((k) => (
                      <div className="tools" key={k}>
                        {k}
                        <button onClick={() => member(k)}>Remove</button>
                      </div>
                    ))}
                    <button onClick={() => change({ ...draft, members: [] })}>
                      Clear members
                    </button>
                  </>
                )}
                <div className="tools">
                  <button className="primary" onClick={() => void save()}>
                    Save {s ? "selection" : "group"}
                  </button>
                  <button onClick={() => void save(false, true)}>
                    Duplicate
                  </button>
                  {!!draft.version && (
                    <button
                      onClick={() => {
                        if (
                          confirm(
                            "Delete this saved item and retain its history?",
                          )
                        )
                          void save(true);
                      }}
                    >
                      Delete
                    </button>
                  )}
                </div>
                <p role="status">
                  {busy ? "Saving…" : note || (dirty ? "Unsaved changes" : "")}
                </p>
                {result != null && (
                  <>
                    <h2>Selection check</h2>
                    <Facts value={result} />
                  </>
                )}
              </section>
            </div>
            <section>
              <h2>Saved selections and groups</h2>
              <div className="tools">
                <button onClick={() => refresh((n) => n + 1)}>
                  Refresh saved revisions
                </button>
                <button onClick={() => archivesOpen(!archives)}>
                  {archives ? "Current only" : "Show history"}
                </button>
              </div>
              <ul>
                {(archives ? data?.records : current)?.map(
                  ({
                    request: a,
                    revision: v,
                    saved,
                    catalogue,
                    preview,
                    restriction,
                  }) => (
                    <li key={a.key + ":" + v}>
                      <strong>
                        {a.name} · {a.selection ? "Selection" : "Group"} ·
                        Revision {v} {a.deleted ? "· Deleted" : ""}
                      </strong>
                      <p>
                        Release {catalogue} · {marketTime(saved)}
                        {data?.version !== catalogue &&
                          " · Market records have changed. A new check uses the latest release."}
                      </p>
                      <div className="tools">
                        {!a.deleted && (
                          <button onClick={() => open({ ...a, version: v })}>
                            Open {a.name}
                          </button>
                        )}
                      </div>
                      <details>
                        <summary>Original choices and outcome</summary>
                        <Facts value={a.selection ?? a.members} />
                        {preview ? (
                          <Facts value={preview} />
                        ) : (
                          <p>
                            {restriction ??
                              "Resolution unavailable or not applicable."}
                          </p>
                        )}
                      </details>
                    </li>
                  ),
                )}
              </ul>
            </section>
          </fieldset>
          {guard && (
            <Dialog
              title="Save changes before leaving?"
              close={stay}
              busy={busy}
            >
              <p role="status">{note}</p>
              <div className="tools">
                <button disabled={busy} onClick={() => void leave(true)}>
                  Save
                </button>
                <button disabled={busy} onClick={() => void leave(false)}>
                  Discard
                </button>
                <button autoFocus onClick={stay}>
                  Stay
                </button>
              </div>
            </Dialog>
          )}
        </main>
      </AppLayout>
    </SessionContext.Provider>
  );
}
