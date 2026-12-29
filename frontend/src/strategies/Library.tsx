import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiRequest } from "@/api/apiClient";
import { savedAt } from "@/app/workspace";
import { post, type Entry, type Review, type Draft } from "./model";
import { Field, Select } from "./Fields";
import type { BacktestRunResponse, SavedSelection } from "@/types/backtest";

import { Orders, type OrderEvent } from "@/components/Orders";
type Attempt = {
  id: string;
  activity: string;
  reason?: string;
  state: string;
  created: string;
  inputs: {
    strategy_params: SavedSelection;
    start: string;
    end: string;
    initial_capital: number;
  };
  values: Record<string, string>;
  summary?: BacktestRunResponse["summary"];
  before_fees?: boolean;
  evidence?: string;
};
type Stats = Partial<BacktestRunResponse["summary"]> & {
  orders?: OrderEvent[];
  result?: string;
  start?: string;
  end?: string;
};
type Research = {
  performance: Record<string, Stats>;
  study: string;
  trial: string;
  revision: string;
  selection: SavedSelection;
  values: Record<string, string>;
  active: boolean;
  candidate: string | null;
  eligible_wfa: boolean;
  eligibility: string;
  reason: string;
  start: string;
  end: string;
  capital: number;
  instrument: string;
  interval: string;
  software: string;
  jobs: { state: string; job_id: string; failure_classification?: string }[];
  history: {
    decision_id: string;
    policy_id: string;
    threshold_text: string;
    outcome: string;
    reason: string;
    evidence_id: string;
  }[];
  windows: {
    decision_id: string;
    outcome: string;
    wfa_verdict: string;
    result_artifact_id: string;
  }[];
  sessions: { session_id: string; state: string; created_at: string }[];
  attempts: { id: string; state: string; reason?: string }[];
};
type Listing = Entry & { runs?: Attempt[]; research?: Research[] };
function History({
  entry,
  assess,
}: {
  entry: Listing;
  assess: (trial: string) => void;
}) {
  const [filter, search] = useState("");
  const [env, pick] = useState("All");
  const include = (e: string) => env === "All" || env === e;
  const match = (a: object) =>
    JSON.stringify(a).toLowerCase().includes(filter.toLowerCase());
  const items = include("Backtesting") ? entry.runs?.filter(match) : [];
  const research = entry.research?.filter(
    (x) =>
      match(x) &&
      (env === "All" ||
        env === "Backtesting" ||
        (env === "WFA" && x.attempts.length) ||
        (env === "Paper Trading" && x.sessions.length)),
  );
  return (
    <details>
      <summary>
        Activity history · {entry.runs?.length ?? "?"} standalone ·{" "}
        {entry.research?.length ?? "?"} registered
      </summary>
      <div className="actions">
        <Select
          label="Environment"
          value={env}
          options={["All", "Backtesting", "WFA", "Paper Trading"]}
          set={pick}
        />
        <Field
          label="Revision, values, date or status"
          value={filter}
          set={search}
        />
      </div>
      {!entry.runs && <p>Standalone history unavailable</p>}
      {!entry.research && (
        <p>Registered research unavailable. Check server bindings.</p>
      )}
      {research?.map((x) => (
        <section key={x.trial}>
          <h3>
            {x.study} · r{x.selection.revision} · {x.instrument} · {x.interval}
          </h3>
          <p>
            {x.start} to {x.end} · ₹{x.capital} ·{" "}
            {Object.entries(x.values)
              .map(([k, v]) => k + " = " + v)
              .join(", ")}
          </p>
          <p>
            Trial {x.trial} · Software {x.software}
            {x.selection.execution && (
              <>
                {" "}
                · Execution {x.interval} · Limit{" "}
                {x.selection.execution.confirmation} · Entry slippage{" "}
                {x.selection.execution.entry.amount}{" "}
                {x.selection.execution.entry.unit} · Exit slippage{" "}
                {x.selection.execution.exit.amount}{" "}
                {x.selection.execution.exit.unit} ·{" "}
                {x.selection.execution.liquidate
                  ? "Close at final opening"
                  : "Retain and value"}
              </>
            )}
          </p>
          {include("Backtesting") &&
            x.jobs.map((j) => (
              <p key={j.job_id}>
                Backtest {j.state} · {j.job_id} {j.failure_classification}
              </p>
            ))}
          {include("WFA") &&
            x.attempts.map((a) => (
              <p key={a.id}>
                <Link to={"/wfa?attempt=" + a.id}>WFA {a.id}</Link> · {a.state}{" "}
                {a.reason}
              </p>
            ))}
          {include("Paper Trading") &&
            x.sessions.map((a) => (
              <p key={a.session_id}>
                Paper {a.state} · {a.session_id} · {a.created_at}
              </p>
            ))}
          <p>
            Paper Trading · {x.eligibility} · {x.reason}
          </p>
          <details>
            <summary>Assessments and policies</summary>
            {Object.entries(x.performance ?? {}).map(
              ([env, s]) =>
                s.orders && (
                  <Orders
                    key={env}
                    activity={env + " " + x.trial}
                    events={s.orders}
                  />
                ),
            )}
            {Object.entries(x.performance ?? {}).map(([env, s]) => (
              <p key={env}>
                {env} · {s.result} · {s.completed_trade_count} trades · Return{" "}
                {s.account_return_pct ?? "Unavailable"}%
              </p>
            ))}
            {x.history.map((h) => (
              <p key={h.decision_id}>
                {h.outcome} · {h.reason} · Policy {h.policy_id} · threshold{" "}
                {h.threshold_text} · Evidence {h.evidence_id}
              </p>
            ))}
            {x.windows.map((w) => (
              <p key={w.decision_id}>
                WFA {w.wfa_verdict} · {w.outcome} · {w.result_artifact_id}
              </p>
            ))}
          </details>
          {entry.record?.state === "Current" && (
            <div className="actions">
              {x.jobs[0]?.state === "SUCCEEDED" && (
                <button onClick={() => assess(x.trial)}>
                  Check historical qualification
                </button>
              )}
              {x.eligible_wfa && (
                <Link
                  to={
                    "/wfa?" +
                    new URLSearchParams({
                      trial: x.trial,
                      revision: x.revision,
                    })
                  }
                >
                  Open WFA
                </Link>
              )}
              {x.eligibility === "Eligible" && x.candidate && (
                <Link
                  to={"/paper?candidate=" + encodeURIComponent(x.candidate)}
                >
                  Open Paper Trading
                </Link>
              )}
            </div>
          )}
        </section>
      ))}
      {items?.length === 0 && include("Backtesting") && (
        <p>No standalone Backtest results</p>
      )}
      {items?.map((a) => (
        <section key={a.id}>
          <h3>
            Revision {a.inputs.strategy_params.revision} · {a.state}
          </h3>
          <p>
            Attempt {a.id} · {a.inputs.start} to {a.inputs.end} · ₹
            {a.inputs.initial_capital}
          </p>
          <p>
            {Object.entries(a.values)
              .map(([k, v]) => k + " = " + v)
              .join(", ")}
          </p>
          {a.reason && <p>{a.reason}</p>}
          {a.summary && (
            <>
              <p>
                {a.before_fees ? "Profit before fees" : "Net"} ₹
                {a.summary.account_pnl} · Return{" "}
                {a.summary.account_return_pct}% · Drawdown{" "}
                {a.summary.max_equity_drawdown_pct}% ·{" "}
                {a.summary.completed_trade_count} completed trades · Win rate{" "}
                {a.summary.completed_trade_count
                  ? a.summary.net_profitable_trade_rate_pct + "%"
                  : "Unavailable"}
              </p>
              <Link
                to={"/backtest?evidence=" + encodeURIComponent(a.evidence!)}
              >
                Open original result
              </Link>
            </>
          )}
        </section>
      ))}
    </details>
  );
}

function Revision({ value }: { value: Draft }) {
  const [data, load] = useState<Review>();
  useEffect(() => {
    let active = true;
    post<Review>("review", value).then(
      (r) => {
        if (active) load(r);
      },
      () => {
        if (active)
          load({ issues: [{ field: "", message: "Review unavailable" }] });
      },
    );
    return () => {
      active = false;
    };
  }, [value]);
  return (
    <div>
      {data?.issues.map((e, i) => (
        <p key={i}>{e.message}</p>
      ))}
      {data?.summary?.map((s, i) => (
        <p key={i}>{s}</p>
      ))}
      {Object.entries(data?.values ?? {}).map(([name, v]) => (
        <p key={name}>
          {name} = {v}
        </p>
      ))}
    </div>
  );
}
function Sets({
  entry,
  action,
}: {
  entry: Entry;
  action: (kind: string, extra?: object) => void;
}) {
  const record = entry.record!,
    params = record.revisions.at(-1)!.definition.parameters;
  const [name, title] = useState(""),
    [selected, pick] = useState<string>(),
    [values, set] = useState(
      Object.fromEntries(params.map((p) => [p.name, p.default])),
    );
  if (!params.length && !Object.keys(record.sets).length) return null;
  return (
    <details>
      <summary>Parameter sets</summary>
      <div className="gridfields">
        {Object.entries(record.sets)
          .filter(([, s]) => !s.deleted)
          .map(([id, s]) => (
            <fieldset key={id}>
              <legend>
                {s.name} · v{s.versions.length}{" "}
                {id === record.default && " · Default"}
              </legend>
              {entry.incompatible.includes(id) && (
                <p>Incompatible with this revision</p>
              )}
              {s.versions.map((vs, i) => (
                <p key={i}>
                  v{i + 1} ·{" "}
                  {Object.entries(vs)
                    .map(([k, v]) => k + " = " + v)
                    .join(", ")}
                </p>
              ))}
              <button
                onClick={() => {
                  pick(id);
                  title(s.name);
                  set(s.versions.at(-1)!);
                }}
              >
                Edit set
              </button>
              {!entry.incompatible.includes(id) && (
                <Link
                  to={
                    "/backtest?strategy=" +
                    [
                      entry.id,
                      record.revisions.length,
                      id,
                      s.versions.length,
                    ].join(":")
                  }
                >
                  Backtest with this set
                </Link>
              )}
              <button onClick={() => action("Default", { selected: id })}>
                Use as default
              </button>
              <button
                onClick={() => {
                  const name = window.prompt("New set name");
                  if (name) action("Copy set", { selected: id, name });
                }}
              >
                Copy set
              </button>
              <button
                onClick={() =>
                  window.confirm("Delete this set for future use?") &&
                  action("Delete set", { selected: id })
                }
              >
                Delete set
              </button>
            </fieldset>
          ))}
      </div>
      <Field label="Set name" value={name} set={title} />
      {params.map((p) => (
        <Field
          key={p.name}
          label={p.name}
          value={values[p.name]}
          set={(v) => set({ ...values, [p.name]: v })}
        />
      ))}
      <button
        disabled={!name}
        onClick={() =>
          action("Save set", {
            name,
            selected,
            values: Object.fromEntries(
              params.map((p) => [p.name, values[p.name]]),
            ),
          })
        }
      >
        Save set
      </button>
      <button
        onClick={() => {
          pick(undefined);
          title("");
          set(Object.fromEntries(params.map((p) => [p.name, p.default])));
        }}
      >
        New set
      </button>
      <button onClick={() => action("Default")}>Use strategy defaults</button>
    </details>
  );
}
export function Library() {
  const [source, selectSource] = useState("Standalone Backtest");
  const [filters, choose] = useState<Record<string, string>>({});
  const [reverse, flip] = useState(false);
  const [list, load] = useState<Listing[]>(),
    [error, fail] = useState(""),
    [busy, wait] = useState(false),
    [refresh, reload] = useState(0);
  const [q, search] = useState(""),
    [state, status] = useState("Current"),
    [fav, only] = useState(false),
    [sort, order] = useState("Last changed"),
    [style, filter] = useState("All");
  const navigate = useNavigate();
  useEffect(() => {
    let active = true;
    apiRequest<Entry[]>(
      "/strategies",
      undefined,
      "Cannot load strategy library.",
    ).then(
      (x) => {
        if (!active) return;
        // Show the saved strategies at once. Their saved results can take a
        // while to load, so each one is filled in as it arrives.
        load((old) =>
          x.map((e) => ({ ...old?.find((o) => o.id === e.id), ...e })),
        );
        fail("");
        x.filter((e) => e.record).forEach(async (e) => {
          const [runs, research] = await Promise.all([
            apiRequest<Attempt[]>(
              "/strategies/" + e.id + "/history",
              undefined,
              "History unavailable",
            ).catch(() => undefined),
            apiRequest<Research[]>(
              "/strategies/" + e.id + "/research",
              undefined,
              "Assessment unavailable",
            ).catch(() => undefined),
          ]);
          if (active)
            load((old) =>
              old?.map((o) => (o.id === e.id ? { ...o, runs, research } : o)),
            );
        });
      },
      () => {
        if (active)
          fail("Cannot load strategies. Retry to check your saved records.");
      },
    );
    return () => {
      active = false;
    };
  }, [refresh]);
  async function manage(entry: Entry, kind: string, extra?: object) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      const result = await post<{ id: string }>(entry.id + "/manage", {
        version: entry.version,
        request: crypto.randomUUID(),
        values: { kind, ...extra },
      });
      if (kind === "Copy") edit(result.id);
      else reload((x) => x + 1);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  function edit(id: string) {
    navigate("/strategies?edit=" + id);
  }
  async function assess(trial: string) {
    if (busy) return;
    wait(true);
    try {
      await post("assess/" + trial, {});
      reload((x) => x + 1);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  function facets(e: Listing) {
    const r = e.record,
      current = r?.revisions.at(-1)?.definition.rules;
    const assessments = e.research?.filter(
      (a) =>
        a.selection.revision === r?.revisions.length &&
        a.selection.selected == null &&
        !Object.keys(a.selection.overrides ?? {}).length,
    );
    const eligibility = !r
      ? "Not assessed"
      : !assessments
        ? "Unknown"
        : (assessments.find((a) => a.eligibility === "Eligible")?.eligibility ??
          assessments[0]?.eligibility ??
          (e.research?.some((a) => a.history.length)
            ? "Reassessment required"
            : "Not assessed"));
    return {
      Exchange: e.exchange,
      "Instrument type": e.instrumentType,
      Instrument: current?.signal,
      Interval: current?.interval,
      Category: r?.category,
      Direction: current?.long
        ? current.short
          ? "Both"
          : "Long"
        : current?.short
          ? "Short"
          : undefined,
      Validity: r ? "Valid" : "Draft",
      Eligibility: eligibility,
      Activity:
        e.runs?.some((a) =>
          ["queued", "preparing", "running", "finalizing", "stopping"].includes(
            a.state,
          ),
        ) || e.research?.some((x) => x.active)
          ? "Running"
          : e.runs?.length || e.research?.length
            ? "History"
            : e.runs && e.research
              ? "Untested"
              : "Unknown",
    };
  }
  const facetsByName = new Map<string, Set<string>>();
  for (const e of list ?? [])
    for (const [key, value] of Object.entries(facets(e)))
      if (value) {
        if (!facetsByName.has(key)) facetsByName.set(key, new Set());
        facetsByName.get(key)!.add(value);
      }
  const metrics = {
    "Net profit": "account_pnl",
    "Return %": "account_return_pct",
    "Drawdown %": "max_equity_drawdown_pct",
    "Win rate %": "net_profitable_trade_rate_pct",
    Trades: "completed_trade_count",
  } as const;
  function latestRun(e: Listing) {
    if (source === "Standalone Backtest") return e.runs?.find((a) => a.summary);
    const link = e.research?.find((x) => x.performance?.[source]);
    if (!link) return;
    const summary = link.performance[source];
    return {
      summary,
      before_fees: undefined,
      inputs: {
        strategy_params: link.selection,
        start: summary.start ?? link.start,
        end: summary.end ?? link.end,
      },
    };
  }
  function metric(e: Listing, label: string) {
    const s = latestRun(e)?.summary;
    if (!s || (label === "Win rate %" && !s.completed_trade_count))
      return undefined;
    return s[metrics[label as keyof typeof metrics]];
  }
  const visible = list
    ?.filter(
      (e) =>
        Object.entries(facets(e)).every(
          ([k, v]) => !filters[k] || filters[k] === "All" || filters[k] === v,
        ) &&
        Object.keys(metrics).every((k) => {
          if (!filters[k]) return true;
          const n = metric(e, k);
          return (
            n != null &&
            (k === "Drawdown %"
              ? n <= Number(filters[k])
              : n >= Number(filters[k]))
          );
        }),
    )
    .filter(
      ({ record: r, draft }) =>
        (r?.state ?? "Current") === state &&
        (!fav || r?.favorite) &&
        (style === "All" ||
          r?.revisions.at(-1)?.definition.rules.style === style) &&
        [
          r?.name,
          r?.category,
          r?.revisions.at(-1)?.definition.rules.signal,
          draft,
        ].some((s) => s?.toLowerCase().includes(q.toLowerCase())),
    )
    .sort((a, b) => {
      const dir = reverse ? -1 : 1;
      if (sort in metrics) {
        const x = metric(a, sort),
          y = metric(b, sort);
        return x == null ? (y == null ? 0 : 1) : y == null ? -1 : dir * (y - x);
      }
      return (
        dir *
        (sort === "Name"
          ? (a.record?.name ?? a.draft ?? "").localeCompare(
              b.record?.name ?? b.draft ?? "",
            )
          : sort === "Created"
            ? (b.record?.revisions[0].saved ?? b.changed) -
              (a.record?.revisions[0].saved ?? a.changed)
            : b.changed - a.changed)
      );
    });
  return (
    <>
      <header className="actions">
        <h1>Strategies</h1>
        <button className="primary" onClick={() => edit(crypto.randomUUID())}>
          Create Strategy
        </button>
      </header>
      <div className="actions">
        <Field label="Name, category or instrument" value={q} set={search} />
        <Select
          label="View"
          value={state}
          options={["Current", "Archived", "Deleted"]}
          set={status}
        />
        <Select
          label="Style"
          value={style}
          options={["All", "Intraday", "Positional"]}
          set={filter}
        />
        <Select
          label="Sort by"
          value={sort}
          options={["Last changed", "Created", "Name", ...Object.keys(metrics)]}
          set={order}
        />
        <label>
          <input
            type="checkbox"
            checked={fav}
            onChange={(e) => only(e.target.checked)}
          />{" "}
          Favourites
        </label>
        <button onClick={() => flip(!reverse)}>Reverse order</button>
      </div>
      <details>
        <summary>More filters and performance</summary>
        <div className="gridfields">
          {Array.from(facetsByName).map(([key, v]) => (
            <Select
              key={key}
              label={key}
              options={["All", ...v]}
              value={filters[key] || "All"}
              set={(value) => choose({ ...filters, [key]: value })}
            />
          ))}
        </div>
        <Select
          label="Performance source"
          value={source}
          options={[
            "Standalone Backtest",
            "Registered Backtest",
            "WFA",
            "Paper Trading",
          ]}
          set={selectSource}
        />
        <p>
          Latest verified result for the source. WFA uses stitched out-of-sample
          returns. Missing measurements are excluded from limits.
        </p>
        <div className="gridfields">
          {Object.keys(metrics).map((k) => (
            <label key={k}>
              {k === "Drawdown %" ? "Maximum" : "Minimum"} {k}
              <input
                type="number"
                value={filters[k] ?? ""}
                onChange={(e) => choose({ ...filters, [k]: e.target.value })}
              />
            </label>
          ))}
        </div>
        <button onClick={() => choose({})}>Clear additional filters</button>
      </details>
      {error && (
        <p role="alert">
          {error} <button onClick={() => reload((x) => x + 1)}>Refresh</button>
        </p>
      )}
      {visible && (
        <p>
          {visible.length} shown ·{" "}
          {list?.filter((x) => x.record?.state === "Current").length} current ·{" "}
          {list?.filter((x) => x.draft !== null).length} drafts
        </p>
      )}
      {visible?.map((entry) => {
        const r = entry.record,
          latest = r?.revisions.at(-1)?.definition.rules;
        const action = (kind: string, extra?: object) =>
          void manage(entry, kind, extra);
        return (
          <article key={entry.id + "-" + entry.version}>
            <h2>{r?.name || entry.draft || "Untitled draft"}</h2>
            <p>
              {r && (
                <>
                  Revision {r.revisions.length} · {r.category} · {latest?.style}{" "}
                  · {latest?.signal} · {latest?.interval} ·{" "}
                </>
              )}
              {entry.draft !== null ? "Unfinished draft · " : ""}
              {savedAt(entry.changed)}
            </p>
            <div className="actions">
              {state === "Current" ? (
                <>
                  <button onClick={() => edit(entry.id)}>
                    {entry.draft !== null ? "Resume draft" : "Edit strategy"}
                  </button>
                  {r && (
                    <>
                      <Link to={"/strategies?setups=" + entry.id}>Named setups</Link>
                      <button
                        onClick={() => {
                          const name = window.prompt("Rename strategy", r.name);
                          if (name) action("Rename", { name });
                        }}
                      >
                        Rename
                      </button>
                      <button onClick={() => action("Favorite")}>
                        {r.favorite ? "Remove favourite" : "Favourite"}
                      </button>
                      <button
                        onClick={() => {
                          const name = window.prompt("Independent copy name");
                          if (name) action("Copy", { name });
                        }}
                      >
                        Copy
                      </button>
                      <button
                        onClick={() =>
                          window.confirm(
                            "Archive this strategy? Running activities will continue.",
                          ) && action("Archive", { confirm: true })
                        }
                      >
                        Archive
                      </button>
                    </>
                  )}
                </>
              ) : (
                <button onClick={() => action("Restore")}>Restore</button>
              )}
              {r &&
                (state === "Deleted" ? (
                  <button
                    onClick={() =>
                      window.confirm(
                        "Permanently remove this strategy? This cannot be undone.",
                      ) && action("Purge", { confirm: true })
                    }
                  >
                    Permanently delete
                  </button>
                ) : (
                  <button
                    onClick={() =>
                      window.confirm(
                        "Move to Deleted strategies? This will not close positions.",
                      ) && action("Delete", { confirm: true })
                    }
                  >
                    Delete
                  </button>
                ))}
            </div>
            {r && (
              <>
                <p>{r.description}</p>
                <details>
                  <summary>Compare revisions</summary>
                  <div className="gridfields">
                    {r.revisions.map((v, i) => (
                      <section key={i}>
                        <h3>
                          Revision {i + 1} · {savedAt(v.saved)}
                        </h3>
                        <Revision value={v.definition} />
                        {state === "Current" && !v.definition.execution_mode && (
                          <Link
                            to={
                              "/backtest?view=studies&strategy=" + entry.id + ":" + (i + 1)
                            }
                          >
                            Open Backtesting with revision {i + 1}
                          </Link>
                        )}
                        {i < r.revisions.length - 1 && state === "Current" && (
                          <button
                            onClick={() =>
                              action("Restore revision", { revision: i + 1 })
                            }
                          >
                            Restore as new revision
                          </button>
                        )}
                      </section>
                    ))}
                  </div>
                </details>
                {state === "Current" && <Sets entry={entry} action={action} />}
                <p>
                  {facets(entry).Direction} · {facets(entry).Activity} · Paper
                  at revision defaults · {facets(entry).Eligibility}
                </p>
                {entry.runs
                  ?.filter((a) =>
                    [
                      "queued",
                      "preparing",
                      "running",
                      "finalizing",
                      "stopping",
                    ].includes(a.state),
                  )
                  .map((a) => (
                    <p key={a.id}>
                      Backtest r{a.inputs.strategy_params.revision} · {a.state}
                    </p>
                  ))}
                {latestRun(entry) && (
                  <p>
                    Latest {source} r
                    {latestRun(entry)?.inputs.strategy_params.revision} ·{" "}
                    {latestRun(entry)?.inputs.start} to{" "}
                    {latestRun(entry)?.inputs.end} ·{" "}
                    {Object.keys(metrics)
                      .map(
                        (k) =>
                          (k === "Net profit" && latestRun(entry)?.before_fees
                            ? "Profit before fees"
                            : k) +
                          " " +
                          (metric(entry, k) ?? "Unavailable"),
                      )
                      .join(" · ")}
                  </p>
                )}
                <History entry={entry} assess={assess} />
              </>
            )}
          </article>
        );
      })}
    </>
  );
}
