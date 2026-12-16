import { useEffect, useEffectEvent, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { apiRequest } from "@/api/apiClient";
import { logs } from "@/diagnostics/system";
import { Button } from "@/components/ui/button";

type Activity = {
  id: string;
  activity: string;
  previous?: string;
  revision?: string;
  updated: string;
  kind: "Backtest" | "WFA";
  state: string;
  reason?: string;
  strategy?: string;
  instrument?: string;
  evidence?: string;
  progress: {
    stage?: string;
    completed?: number;
    total?: number;
    windows?: number;
    total_windows?: number;
    phase?: string;
    bars?: number;
    total_bars?: number;
    instrument?: string;
    strategy?: string;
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
type Detail = {
  attempts: Activity[];
  results?: Record<string, { decision: string; outcome: string }>;
};
const active = ["queued", "preparing", "running", "finalizing", "stopping"];
const retryable = ["interrupted", "cancelled", "failed"];

export function ResearchActivities({
  submitted,
  open,
}: {
  submitted: string;
  open: (evidence: string) => void;
}) {
  const [data, setData] = useState<Overview>();
  const [error, setError] = useState("");
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sequence, refresh] = useState(0);
  const [expanded, expand] = useState("");
  const [detail, setDetail] = useState<Detail>();
  const [chosen, select] = useState<string[]>([]);
  const pending = useRef(new Map<string, string>());
  const loaded = useRef("");
  const onUpdate = useEffectEvent((view: Overview) => {
    const item = view.activities.find((a) => a.activity === submitted);
    if (
      item?.state === "completed" &&
      item.evidence &&
      loaded.current !== item.id
    ) {
      loaded.current = item.id;
      open(item.evidence);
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
        if (expanded && expanded !== "all") {
          const result = await apiRequest<Detail>(
            "/activities/" + expanded,
            undefined,
            "History unavailable.",
          );
          if (!live) return;
          setDetail(result);
        }
        setData(view);
        setStale(false);
        onUpdate(view);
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
  }, [submitted, sequence, expanded]);

  async function act(
    path: string,
    input?: { revision: string; trials: string[] },
  ) {
    if (busy) return;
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
      if (input) select([]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Refresh activity status.");
    } finally {
      setBusy(false);
      refresh((x) => x + 1);
    }
  }
  if (stale)
    return (
      <p role="alert">
        Activity status unavailable. Check the server before retrying.{" "}
        <button onClick={() => refresh((x) => x + 1)}>Refresh</button>
      </p>
    );
  if (!data || (!data.activities.length && !data.jobs.length)) return null;
  return (
    <section
      aria-label="Research activities"
      className="my-4 rounded-lg border p-4"
    >
      <h2 className="font-semibold">Research activities</h2>
      <p className="text-sm">
        Up to {data.capacity} at once. You can leave this page while research
        runs.
      </p>
      {error && <p role="alert">{error}</p>}
      {data.activities.map((a, i) => {
        const p = a.progress;
        return (
          <article
            key={a.id}
            className="my-2 border-t py-3 text-sm wrap-anywhere"
            hidden={
              i >= 5 &&
              !active.includes(a.state) &&
              a.activity !== submitted &&
              expanded !== "all" &&
              expanded !== a.id
            }
          >
            <strong>
              {a.kind} · {a.instrument ?? p.instrument}{" "}
              {a.strategy ?? p.strategy} · {a.state}
            </strong>
            <p>
              {a.revision && <>Revision {a.revision} · </>}
              {new Date(a.updated).toLocaleString()} · {a.id.slice(0, 8)}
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
            {a.reason && <p>{a.reason}</p>}
            <div className="mt-2 flex flex-wrap items-center gap-3">
              {active.includes(a.state) && a.state !== "stopping" && (
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() => act("/activities/" + a.id + "/cancel")}
                >
                  Cancel {a.kind}
                </Button>
              )}
              {retryable.includes(a.state) && (
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() => act("/activities/" + a.id + "/retry")}
                >
                  {a.kind === "WFA"
                    ? "Resume incomplete WFA"
                    : "Retry Backtest"}
                </Button>
              )}
              {a.evidence && (
                <Button variant="outline" onClick={() => open(a.evidence!)}>
                  Open result
                </Button>
              )}
              <button
                onClick={() => {
                  setDetail(undefined);
                  expand(expanded === a.id ? "" : a.id);
                }}
              >
                {expanded === a.id ? "Hide attempts" : "View attempts"}
              </button>
              <Link className="diagnostic-link" to={logs + "?activity=" + a.id}>
                Diagnostics
              </Link>
            </div>
            {expanded === a.id && detail && (
              <ul>
                {detail.attempts.map((x) => (
                  <li key={x.id}>
                    {x.id} · {x.state} · {new Date(x.updated).toLocaleString()}
                  </li>
                ))}
                {Object.entries(detail.results ?? {}).map(([trial, r]) => (
                  <li key={trial}>
                    Trial {trial} · {r.outcome} · {r.decision}
                  </li>
                ))}
              </ul>
            )}
          </article>
        );
      })}
      {data.activities.length > 5 && (
        <button onClick={() => expand(expanded === "all" ? "" : "all")}>
          Recent activity history
        </button>
      )}
      {data.jobs.length > 0 && !data.registered_ready && (
        <p>
          Registered execution unavailable. Check server instrument and provider
          bindings.
        </p>
      )}
      {[...new Set(data.jobs.map((j) => j.revision))].map((revision) => {
        const group = data.jobs.filter((j) => j.revision === revision);
        const trials = group
          .filter(
            (j) => chosen.includes(j.trial) && data.eligible.includes(j.trial),
          )
          .map((j) => j.trial);
        return (
          <details key={revision} className="my-2 wrap-anywhere">
            <summary>
              Study {revision} ·{" "}
              {group.filter((j) => j.state === "SUCCEEDED").length}/
              {group.length} successful
            </summary>
            {group.map((j) => (
              <div
                key={j.id}
                className="my-2 flex flex-wrap items-center gap-2"
              >
                {data.eligible.includes(j.trial) && (
                  <input
                    type="checkbox"
                    aria-label={"Select for WFA " + j.trial}
                    checked={chosen.includes(j.trial)}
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
                      disabled={busy}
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
                      disabled={busy}
                      onClick={() => act("/activities/jobs/" + j.id + "/retry")}
                    >
                      Retry trial
                    </Button>
                  )}
              </div>
            ))}
            {group.some((j) => ["QUEUED", "RUNNING"].includes(j.state)) && (
              <Button
                disabled={busy}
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
                disabled={busy}
                onClick={() => act("/activities/wfa", { revision, trials })}
              >
                Start WFA
              </Button>
            )}
          </details>
        );
      })}
    </section>
  );
}
