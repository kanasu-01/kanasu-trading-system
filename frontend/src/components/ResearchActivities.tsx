import { SessionContext } from "@/auth/session";
import { useContext, useEffect, useEffectEvent, useRef, useState } from "react";
import { Facts } from "./MarketEvidence";
import { Link, useSearchParams } from "react-router-dom";
import { apiRequest } from "@/api/apiClient";
import { marketTime } from "@/lib/display";
import { logs, System } from "@/diagnostics/system";
import { counts, type Heading } from "@/backtest/runs";
import { Button } from "@/components/ui/button";

type Activity = {
  id: string;
  activity: string;
  previous?: string;
  revision?: string;
  updated: string;
  kind: "Backtest" | "WFA";
  walk_forward?: boolean;
  state: string;
  reason?: string;
  strategy?: string;
  instrument?: string;
  evidence?: string;
  /** The run of several stocks this activity belongs to. */
  run?: string;
  progress: {
    stage?: string;
    completed?: number;
    total?: number;
    windows?: number;
    total_windows?: number;
    window_dates?: string[];
    phase?: string;
    bars?: number;
    total_bars?: number;
    instrument?: string;
    strategy?: string;
    gaps?: {
      period: string;
      interval: string;
      start: string;
      end: string;
      reason?: string;
    }[];
  };
};
type Job = {
  id: string;
  trial: string;
  revision: string;
  state: string;
  instrument: string;
  cancel_requested?: string;
  disposition: string;
  progress: Activity["progress"];
  reason?: string;
};
type Overview = {
  activities: Activity[];
  jobs: Job[];
  capacity: number;
  registered_ready: boolean;
  eligible: string[];
};
type Detail = Activity & {
  configuration?: {
    market?: object;
    selected?: { trial: string; market?: object }[];
  };
  attempts: Activity[];
  results?: Record<
    string,
    { decision: string; outcome: string; result?: string }
  >;
};
const active = ["queued", "preparing", "running", "finalizing", "stopping"];
// A Walk-Forward of a named setup opens by its activity; other runs by their evidence.
const resultOf = (a: Activity) =>
  a.walk_forward ? (a.state === "completed" ? a.id : undefined) : a.evidence;
const retryable = ["interrupted", "cancelled", "failed"];

export function ResearchActivities({
  submitted,
  open,
  wfa = false,
  walk = false,
  runs,
  only = "",
  openRun,
  changed,
}: {
  /** Runs of several stocks, each shown as one entry in place of its stocks. */
  runs?: Heading[];
  /** Beside one run's table: only its stocks that did not finish. */
  only?: string;
  openRun?: (run: string) => void;
  changed?: () => void;
  submitted: string;
  wfa?: boolean;
  /** Only Walk-Forward runs of named setups. */
  walk?: boolean;
  open?: (evidence: string) => void;
}) {
  const [data, setData] = useState<Overview>();
  const [error, setError] = useState("");
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sequence, refresh] = useState(0);
  const [params, setParams] = useSearchParams();
  const [local, expand] = useState("");
  const requested = wfa ? params.get("attempt") : null;
  const expanded = requested ?? local;
  const auth = useContext(SessionContext);
  const draft = auth?.forms.wfa;
  const [localQuery, localSearch] = useState("");
  const [localPicks, setPicks] = useState<Record<string, string[]>>({});
  const trial = wfa ? params.get("trial") : null;
  const revision = trial ? params.get("revision") : null;
  const query = trial ?? draft?.values.query ?? localQuery;
  const picks: Record<string, string[]> = walk
    ? {}
    : trial && revision
      ? { [revision]: [trial] }
      : draft
        ? JSON.parse(draft.values.selections || "{}")
        : localPicks;
  const chosen = Object.values(picks).flat();
  const blocked = !!auth && !draft;
  function change(selections: Record<string, string[]>, filter = query) {
    if (trial) {
      const next = new URLSearchParams(params);
      next.delete("trial");
      next.delete("revision");
      setParams(next, { replace: true });
    }
    if (auth) {
      if (draft)
        auth.edit("wfa", {
          selections: JSON.stringify(selections),
          query: filter,
        });
    } else {
      setPicks(selections);
      localSearch(filter);
    }
  }
  function select(items: string[]) {
    const next: Record<string, string[]> = {};
    for (const trial of items) {
      const study =
        Object.keys(picks).find((k) => picks[k].includes(trial)) ??
        data?.jobs.find((j) => j.trial === trial)?.revision;
      if (study) (next[study] ??= []).push(trial);
    }
    change(next);
  }
  const { stale: offline, status } = useContext(System);
  const unavailable =
    offline ||
    status?.services.some(
      (s) => s.name === "Walk-Forward Analysis" && s.state === "Unavailable",
    );
  const [detail, setDetail] = useState<Detail>();
  const [failed, fail] = useState("");
  const [all, showAll] = useState(false);
  useEffect(() => {
    if (requested === null && !expanded) return;
    let current = true;
    let timer: number;
    async function inspect() {
      try {
        if (!/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(expanded))
          throw Error();
        const response = await apiRequest<Detail>(
          "/activities/" + expanded,
          undefined,
          "History unavailable.",
        );
        if (!current) return;
        if (response.id !== expanded || (wfa && response.kind !== "WFA"))
          throw Error();
        setDetail(response);
        fail("");
        if (active.includes(response.state))
          timer = window.setTimeout(inspect, 2000);
      } catch {
        if (current) fail(expanded);
      }
    }
    void inspect();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [expanded, requested, wfa, sequence]);

  const pending = useRef(new Map<string, string>());
  const loaded = useRef("");
  const onUpdate = useEffectEvent((view: Overview) => {
    const item = view.activities.find((a) => a.activity === submitted);
    const result = item?.state === "completed" ? resultOf(item) : undefined;
    // A run of several stocks keeps its table on screen instead of opening one stock.
    if (item && !item.run && result && loaded.current !== item.id) {
      loaded.current = item.id;
      open?.(result);
    }
  });
  useEffect(() => {
    let live = true;
    let timer: number;
    async function poll() {
      let delay = 4000;
      try {
        const view = await apiRequest<Overview>(
          "/activities",
          undefined,
          "Status unavailable.",
        );
        if (!live) return;
        if (
          view.activities.some((a) => active.includes(a.state)) ||
          view.jobs.some((j) => ["QUEUED", "RUNNING"].includes(j.state))
        )
          delay = 1000;
        const mine = {
          ...view,
          jobs: walk ? [] : view.jobs,
          activities: view.activities.filter((a) => !!a.walk_forward === walk),
        };
        setData(mine);
        setStale(false);
        onUpdate(mine);
      } catch {
        if (live) setStale(true);
      } finally {
        if (live) timer = window.setTimeout(poll, delay);
      }
    }
    void poll();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [submitted, sequence, walk]);

  async function act(
    path: string,
    input?: { revision: string; trials: string[] },
  ) {
    if (busy || offline || (input && unavailable)) return;
    if (
      path.endsWith("/cancel") &&
      !window.confirm(
        walk
          ? "Request cancellation? No partial result is kept."
          : "Request cancellation? Completed evidence will be preserved.",
      )
    )
      return;
    if (path.endsWith("/stop") && !window.confirm("Stop the remaining tests? Finished ones are kept."))
      return;
    const body = JSON.stringify(input);
    const signature = path + body;
    const id = pending.current.get(signature) ?? crypto.randomUUID();
    pending.current.set(signature, id);
    setError("");
    setBusy(true);
    try {
      await apiRequest(
        path,
        {
          method: "POST",
          headers: { "X-Request-ID": id, "Content-Type": "application/json" },
          body,
        },
        "Check activity status before trying again.",
      );
      pending.current.delete(signature);
      if (input) select(chosen.filter((t) => !input.trials.includes(t)));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Refresh activity status.");
    } finally {
      setBusy(false);
      refresh((x) => x + 1);
      changed?.();
    }
  }
  const lost = stale && (
    <p role="alert">
      Activity status unavailable. Check the server before retrying.{" "}
      <button onClick={() => refresh((x) => x + 1)}>Refresh</button>
    </p>
  );
  if (!data) return lost || <p role="status">Loading research activities…</p>;
  const selected =
    detail?.id === expanded && failed !== expanded ? detail : undefined;
  const activities = data.activities.filter(
    (a) =>
      (!wfa || a.kind === "WFA") &&
      (!runs || (only ? a.run === only && retryable.includes(a.state) : !a.run)),
  );
  const entries = only ? [] : (runs ?? []);
  if (selected && !activities.some((a) => a.id === selected.id))
    activities.unshift(selected);
  const filter = query.trim().toLowerCase();
  const matches = data.jobs.filter((j) =>
    [j.revision, j.trial, j.instrument, j.state].some((v) =>
      v.toLowerCase().includes(filter),
    ),
  );
  const eligible = new Set(data.eligible);
  const invalid = Object.entries(picks).flatMap(([rev, ids]) =>
    ids.filter(
      (id) =>
        !eligible.has(id) ||
        !data.jobs.some((j) => j.revision === rev && j.trial === id),
    ),
  );
  const selection = chosen.filter((t) => !invalid.includes(t));
  const locked = busy || offline || stale;
  if (only && !activities.length) return null;
  if (
    !chosen.length &&
    !wfa &&
    !activities.length &&
    !entries.length &&
    !data.jobs.length &&
    !stale
  )
    return (
      <p className="my-4 text-sm text-slate-400">
        No recent {walk ? "Walk-Forward runs" : "research activities"}.
      </p>
    );
  const matchingIds = new Set(matches.map((j) => j.id));
  const groups = new Map<string, Job[]>();
  for (const job of data.jobs) {
    const group = groups.get(job.revision) ?? [];
    group.push(job);
    groups.set(job.revision, group);
  }

  return (
    <section
      aria-label="Research activities"
      className="my-4 rounded-lg border p-4"
    >
      <h2 className="font-semibold">{only ? "Stocks that did not finish" : "Research activities"}</h2>
      <p className="text-sm">
        Up to {data.capacity} at once. You can leave this page while research
        runs.
      </p>
      {!!invalid.length && (
        <p role="alert" className="wrap-anywhere">
          WFA selection needs review. Missing or no longer eligible:{" "}
          {invalid.join(", ")}. No subset will start automatically.{" "}
          <button disabled={busy} onClick={() => select(selection)}>
            Remove unavailable choices
          </button>
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {lost}
      {(offline || stale) && (
        <p>
          Current activity unknown. Showing last confirmed records with their
          update times.
        </p>
      )}
      {busy && <p role="status">Sending request…</p>}
      {!activities.length && !entries.length && !walk && (
        <p>No recent {wfa ? "WFA" : "research"} activities.</p>
      )}
      {unavailable && (
        <p role="alert">
          WFA status unavailable. Check services before starting.
        </p>
      )}
      {(requested !== null || expanded) &&
        !selected &&
        (failed === expanded ? (
          <p role="alert">
            Attempt unavailable. Check the link and access, or{" "}
            <button onClick={() => refresh((x) => x + 1)}>retry history</button>
            .
          </p>
        ) : (
          <p role="status">Loading attempt…</p>
        ))}
      {entries.map((run, i) => (
        <article
          key={run.id}
          className="my-2 border-t py-3 text-sm wrap-anywhere"
          hidden={i >= 5 && !run.waiting && !all}
        >
          <strong>
            {walk ? "Walk-Forward" : "Backtest"} · {run.name} ·{" "}
            {run.waiting ? "running" : run.stopped ? "stopped" : "finished"}
          </strong>
          <p>{counts(run)}</p>
          <p>
            {run.first} to {run.last} · run {marketTime(run.started)}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            {!!run.waiting && (
              <Button
                variant="outline"
                disabled={locked}
                onClick={() => act("/backtesting/runs/" + run.id + "/stop")}
              >
                {walk ? "Cancel" : "Stop"}
              </Button>
            )}
            {openRun && (
              <Button variant="outline" onClick={() => openRun(run.id)}>
                Open all stocks
              </Button>
            )}
          </div>
        </article>
      ))}
      {activities.map((a, i) => {
        const p = a.progress;
        const name = a.walk_forward ? "Walk-Forward" : a.kind;
        const result = resultOf(a);
        return (
          <article
            key={a.id}
            className="my-2 border-t py-3 text-sm wrap-anywhere"
            hidden={
              i >= 5 &&
              !active.includes(a.state) &&
              a.activity !== submitted &&
              !all &&
              expanded !== a.id
            }
          >
            <strong>
              {name} · {a.instrument ?? p.instrument}{" "}
              {a.strategy ?? p.strategy} · {a.state}
              {active.includes(a.state) &&
                !p.total &&
                !p.total_bars &&
                !p.total_windows && (
                  <progress
                    className="ml-2 max-w-full"
                    aria-label={name + " " + a.state}
                  />
                )}
            </strong>
            <p>
              {a.revision && <>Revision {a.revision} · </>}
              {marketTime(a.updated)} · {a.id.slice(0, 8)}
            </p>
            {p.stage && (
              <p>
                {active.includes(a.state) ? p.stage : "Last recorded work"}
                {p.total != null && (
                  <>
                    {" "}
                    · {p.completed}/{p.total} candidates
                  </>
                )}
                {p.total_windows != null && (
                  <>
                    {" "}
                    · {p.windows}/{p.total_windows} windows
                  </>
                )}
                {p.bars != null && (
                  <>
                    {" "}
                    · {p.phase} {p.bars}
                    {p.total_bars != null && "/" + p.total_bars} bars
                  </>
                )}
              </p>
            )}
            {!!p.window_dates?.length && (
              <details>
                <summary>Windows ({p.window_dates.length})</summary>
                <ul>
                  {p.window_dates.map((text) => (
                    <li key={text}>{text}</li>
                  ))}
                </ul>
              </details>
            )}
            {a.reason && <p>{a.reason}</p>}
            {!!p.gaps?.length && (
              <details open>
                <summary>Missing historical periods ({p.gaps.length})</summary>
                <ul>{p.gaps.map((gap) => (
                  <li key={gap.period + gap.start}>
                    {gap.period} · {gap.interval} · {marketTime(gap.start)} to {marketTime(gap.end)}
                    {gap.reason && " · " + gap.reason}
                  </li>
                ))}</ul>
              </details>
            )}
            <div className="mt-2 flex flex-wrap items-center gap-3">
              {active.includes(a.state) && a.state !== "stopping" && (
                <Button
                  variant="outline"
                  disabled={locked}
                  onClick={() => act("/activities/" + a.id + "/cancel")}
                >
                  Cancel {name}
                </Button>
              )}
              {retryable.includes(a.state) && (
                <Button
                  variant="outline"
                  disabled={locked || (a.kind === "WFA" && unavailable)}
                  onClick={() => act("/activities/" + a.id + "/retry")}
                >
                  {a.kind === "WFA"
                    ? "Resume incomplete WFA"
                    : "Retry " + name}
                </Button>
              )}
              {open && result && (
                <Button variant="outline" onClick={() => open(result)}>
                  Open result
                </Button>
              )}
              <button
                onClick={() => {
                  setDetail(undefined);
                  fail("");
                  const next = expanded === a.id ? "" : a.id;
                  if (wfa) setParams(next ? { attempt: next } : {});
                  else expand(next);
                }}
              >
                {expanded === a.id ? "Hide attempts" : "View attempts"}
              </button>
              <Link className="diagnostic-link" to={logs + "?activity=" + a.id}>
                Diagnostics
              </Link>
            </div>
            {expanded === a.id && selected && (
              <ul>
                {selected.attempts.map((x) => (
                  <li key={x.id}>
                    {x.id} · {x.state} · {marketTime(x.updated)}
                  </li>
                ))}
                {Object.entries(selected.results ?? {}).map(([trial, r]) => (
                  <li key={trial}>
                    Trial {trial} · {r.outcome} · {r.decision}
                    {r.result && " · Result " + r.result}
                  </li>
                ))}
                {selected.configuration?.market && (
                  <li>
                    <details className="market">
                      <summary>Recorded market checks</summary>
                      <Facts value={selected.configuration.market} />
                    </details>
                  </li>
                )}
                {selected.configuration?.selected?.map(
                  (item) =>
                    item.market && (
                      <li key={item.trial}>
                        <details className="market">
                          <summary>Market checks · {item.trial}</summary>
                          <Facts value={item.market} />
                        </details>
                      </li>
                    ),
                )}
              </ul>
            )}
          </article>
        );
      })}
      {(activities.length > 5 || entries.length > 5) && (
        <button onClick={() => showAll(!all)}>Recent activity history</button>
      )}
      {(wfa || data.jobs.length > 0) && (
        <h3 className="mt-5 font-semibold">Registered trials</h3>
      )}
      {(wfa || data.jobs.length > 0) && !data.eligible.length && (
        <p>
          To start WFA, complete a registered study and qualify trials under the
          active policy. Check the study evidence and server bindings if no
          trials are eligible.
        </p>
      )}
      {!!data.jobs.length && (
        <div className="actions my-2">
          <label>
            Find trials{" "}
            <input
              type="search"
              value={query}
              maxLength={128}
              disabled={blocked || busy}
              onChange={(e) => change(picks, e.target.value)}
            />
          </label>
          {matches.length} of {data.jobs.length} · {selection.length} selected
          <button
            disabled={busy || blocked || !chosen.length}
            onClick={() => select([])}
          >
            Clear selection
          </button>
          {!matches.length && (
            <p>No matching trials. Clear the search to see all.</p>
          )}
        </div>
      )}
      {data.jobs.length > 0 && !data.registered_ready && (
        <p>
          Registered execution unavailable. Check server instrument and provider
          bindings.
        </p>
      )}
      {[...new Set(matches.map((j) => j.revision))].map((revision) => {
        const group = groups.get(revision)!;
        const trials = group
          .filter((j) => selection.includes(j.trial))
          .map((j) => j.trial);
        return (
          <details
            open={trial ? true : undefined}
            key={revision}
            className="my-2 wrap-anywhere"
          >
            <summary>
              Study {revision} ·{" "}
              {group.filter((j) => j.state === "SUCCEEDED").length}/
              {group.length} successful
            </summary>
            {group
              .filter(
                (j) => matchingIds.has(j.id) || selection.includes(j.trial),
              )
              .map((j) => (
                <div
                  key={j.id}
                  className="my-2 flex flex-wrap items-center gap-2"
                >
                  {eligible.has(j.trial) && (
                    <input
                      type="checkbox"
                      aria-label={"Select for WFA " + j.trial}
                      disabled={blocked || busy || invalid.includes(j.trial)}
                      checked={selection.includes(j.trial)}
                      onChange={(e) =>
                        select(
                          e.target.checked
                            ? [...chosen, j.trial]
                            : chosen.filter((t) => t !== j.trial),
                        )
                      }
                    />
                  )}
                  <span>
                    {j.instrument} · {j.trial} ·{" "}
                    {j.cancel_requested && j.state === "RUNNING"
                      ? "Stopping"
                      : j.state}
                    {j.state === "RUNNING" && j.progress.stage && (
                      <> · {j.progress.stage}</>
                    )}
                    {j.progress.bars != null && (
                      <>
                        {" "}
                        · {j.progress.bars}/{j.progress.total_bars} bars
                      </>
                    )}
                    {j.reason && <> · {j.reason}</>}
                  </span>
                  {["QUEUED", "RUNNING"].includes(j.state) &&
                    !j.cancel_requested && (
                      <Button
                        disabled={locked}
                        onClick={() =>
                          act("/activities/jobs/" + j.id + "/cancel")
                        }
                      >
                        Cancel trial
                      </Button>
                    )}
                  {retryable.includes(j.disposition.toLowerCase()) &&
                    !["QUEUED", "RUNNING"].includes(j.state) && (
                      <Button
                        disabled={locked}
                        onClick={() =>
                          act("/activities/jobs/" + j.id + "/retry")
                        }
                      >
                        Retry trial
                      </Button>
                    )}
                </div>
              ))}
            {group.some((j) => ["QUEUED", "RUNNING"].includes(j.state)) && (
              <Button
                disabled={locked}
                onClick={() =>
                  act(
                    "/research/study-revisions/" +
                      encodeURIComponent(revision) +
                      "/cancel",
                  )
                }
              >
                Cancel batch
              </Button>
            )}
            {!!trials.length && (
              <Button
                disabled={
                  locked || unavailable || blocked || invalid.length > 0
                }
                onClick={() => act("/activities/wfa", { revision, trials })}
              >
                Start WFA ({trials.length})
              </Button>
            )}
          </details>
        );
      })}
    </section>
  );
}
