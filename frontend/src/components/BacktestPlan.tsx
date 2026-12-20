import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { local } from "./useMarket";
import { apiRequest } from "@/api/apiClient";
import { read, write, type Snapshot } from "@/app/workspace";
import type { BacktestRunRequest } from "@/types/backtest";
import { Button } from "@/components/ui/button";
import { marketTime, money } from "@/lib/display";

export type Universe =
  | { index: string }
  | { group: string; revision: number }
  | { exchange: string; segment: string };
export type Plan = {
  study: string;
  tests: BacktestRunRequest[];
  universe?: Universe;
};
type Candidate = {
  id: number;
  symbol: string;
  start: string;
  end: string;
  resolution: string;
  capital: number;
  state: "Ready" | "Blocked";
  reason?: string;
  instrument?: string;
  recovery?: { start: string; end: string };
  recoverable?: boolean;
  preparation?: { start: string; end: string } | null;
};
type Preview = {
  preview: string;
  tests: Candidate[];
  ready: number;
  total: number;
};
type Saved = {
  id: string;
  name: string;
  description: string;
  created: string;
  updated: string;
  plan: Plan;
};
type Library = { plans: Saved[] };

function post<T>(url: string, body: object, id?: string) {
  return apiRequest<T>(
    url,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(id ? { "X-Request-ID": id } : {}),
      },
      body: JSON.stringify(body),
    },
    "Check server status before retrying.",
  );
}

export function BacktestPlan({
  plan,
  load,
  submitted,
}: {
  plan?: Plan;
  load: (plan: Plan) => void;
  submitted: (id: string) => void;
}) {
  const [checked, check] = useState<Preview>();
  const [selected, choose] = useState<number[]>([]);
  const [busy, wait] = useState(false);
  const [message, report] = useState("");
  const [library, setLibrary] = useState<Snapshot<Library>>();
  const request = useRef<{ signature: string; id: string }>(undefined);
  const [saved, pick] = useState("");
  const [name, rename] = useState("");
  const [description, describe] = useState("");
  const signature = plan ? JSON.stringify(plan) : "";
  const reviewed = useRef("");
  const confirm = reviewed.current === signature ? checked : undefined;

  useEffect(() => {
    let live = true;
    read<Library>("backtest-plans").then(
      (result) => {
        if (live) setLibrary(result);
      },
      () => {
        if (live) report("Saved configurations unavailable.");
      },
    );
    return () => {
      live = false;
    };
  }, []);

  async function ready() {
    if (!plan || busy) return;
    wait(true);
    report("");
    check(undefined);
    try {
      const result = await post<Preview>("/backtesting/preview", plan);
      reviewed.current = signature;
      check(result);
      choose(
        result.ready === result.total
          ? result.tests.map((item) => item.id)
          : [],
      );
    } catch (error) {
      report((error as Error).message);
    } finally {
      wait(false);
    }
  }

  async function start() {
    if (!plan || !confirm || !selected.length || busy) return;
    const body = {
      plan,
      preview: confirm.preview,
      selected: [...selected].sort((a, b) => a - b),
    };
    const key = confirm.preview + "/" + body.selected.join(",");
    if (request.current?.signature !== key) {
      let id: string = crypto.randomUUID();
      try {
        const prior = sessionStorage.getItem("kanasu-backtest-start");
        if (prior?.startsWith(key + "/")) id = prior.slice(key.length + 1);
        sessionStorage.setItem("kanasu-backtest-start", key + "/" + id);
      } catch {
        /* An in-memory request identity still protects this page. */
      }
      request.current = { signature: key, id };
    }
    wait(true);
    report("");
    try {
      const result = await post<{ id: string }>(
        "/backtesting/batches",
        body,
        request.current.id,
      );
      submitted(result.id);
      request.current = undefined;
      try {
        sessionStorage.removeItem("kanasu-backtest-start");
      } catch {
        /* Optional browser storage. */
      }
      report("Backtest accepted. Follow the individual tests in Activities.");
      check(undefined);
    } catch (error) {
      report((error as Error).message);
    } finally {
      wait(false);
    }
  }

  const plans = library?.values?.plans ?? [];
  const current = plans.find((item) => item.id === saved);

  async function persist(action: "save" | "copy" | "rename" | "delete") {
    if (!library || busy || (action !== "delete" && !name.trim())) return;
    const target =
      action === "copy" || action === "rename" ? current?.plan : plan;
    if (action !== "delete" && !target) return;
    if (
      action === "delete" &&
      (!current || !window.confirm("Delete this reusable configuration?"))
    )
      return;
    const now = new Date().toISOString();
    const existing = action === "copy" ? undefined : current;
    const next =
      action === "delete"
        ? plans.filter((item) => item.id !== saved)
        : [
            ...plans.filter((item) => item.id !== existing?.id),
            {
              id: existing?.id ?? crypto.randomUUID(),
              created: existing?.created ?? now,
              updated: now,
              name: name.trim(),
              description,
              plan: target!,
            },
          ];
    wait(true);
    report("");
    try {
      const result = await write("backtest-plans", library.version, {
        plans: next,
      });
      setLibrary(result);
      pick(action === "delete" ? "" : (next.at(-1)?.id ?? ""));
      report(
        action === "delete" ? "Configuration deleted." : "Configuration saved.",
      );
    } catch (error) {
      report((error as Error).message);
    } finally {
      wait(false);
    }
  }

  return (
    <section className="space-y-3" aria-label="Backtest plan">
      <h3 className="font-medium">Backtest plan</h3>
      <p>{plan?.tests.length ?? 0} proposed independent tests</p>
      <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          onClick={() => void ready()}
          disabled={busy || !plan}
        >
          Check readiness
        </Button>
        <Button
          onClick={() => void start()}
          disabled={busy || !confirm || !selected.length}
        >
          Start Backtest
        </Button>
      </div>
      {confirm && (
        <div className="space-y-2">
          <p>
            {confirm.ready} ready of {confirm.total}. {selected.length}{" "}
            selected.
          </p>
          {confirm.ready < confirm.total && (
            <p>
              Choose which ready tests to submit. The Study retains the proposed
              tests and exclusions.
            </p>
          )}
          {confirm.tests.map((item) => (
            <div key={item.id} className="rounded border border-slate-700 p-2">
              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  checked={selected.includes(item.id)}
                  disabled={item.state !== "Ready" || busy}
                  onChange={(event) =>
                    choose(
                      event.target.checked
                        ? [...selected, item.id]
                        : selected.filter((i) => i !== item.id),
                    )
                  }
                />
                <span>
                  Test {item.id + 1} · {item.symbol} · {item.resolution} ·{" "}
                  {money(item.capital)} · {item.state}
                </span>
              </label>
              <p>
                {marketTime(item.start)} to {marketTime(item.end)}
              </p>
              {item.preparation && (
                <p>
                  Preparation from {marketTime(item.preparation.start)} to{" "}
                  {marketTime(item.preparation.end)}
                </p>
              )}
              {item.reason && (
                <p>
                  {item.reason}{" "}
                  {item.recoverable && (
                    <Link
                      className="diagnostic-link"
                      to="/market"
                      state={{
                        historyRequest: {
                          instrument: item.instrument,
                          symbol: item.symbol,
                          interval: item.resolution,
                          start: local(item.recovery?.start ?? item.start),
                          end: local(item.recovery?.end ?? item.end),
                        },
                      }}
                    >
                      Obtain required history
                    </Link>
                  )}
                </p>
              )}
            </div>
          ))}
        </div>
      )}
      <details className="space-y-2">
        <summary>Reusable configurations</summary>
        <label className="block">
          Saved configuration
          <select
            className="bg-slate-900 p-2"
            value={saved}
            onChange={(event) => {
              const item = plans.find(
                (entry) => entry.id === event.target.value,
              );
              pick(event.target.value);
              rename(item?.name ?? "");
              describe(item?.description ?? "");
            }}
          >
            <option value="">New configuration</option>
            {plans.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          Configuration name
          <input
            className="bg-slate-900 p-2"
            value={name}
            onChange={(event) => rename(event.target.value)}
            maxLength={96}
          />
        </label>
        <label className="block">
          Description
          <input
            className="bg-slate-900 p-2"
            value={description}
            onChange={(event) => describe(event.target.value)}
            maxLength={1000}
          />
        </label>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={!current || busy}
            onClick={() => current && load(current.plan)}
          >
            Load settings
          </Button>
          <Button
            variant="outline"
            disabled={!plan || !name.trim() || !library || busy}
            onClick={() => void persist("save")}
          >
            Save configuration
          </Button>
          <Button
            variant="outline"
            disabled={!current || !name.trim() || busy}
            onClick={() => void persist("copy")}
          >
            Duplicate
          </Button>
          <Button
            variant="outline"
            disabled={!current || !name.trim() || busy}
            onClick={() => void persist("rename")}
          >
            Rename
          </Button>
          <Button
            variant="outline"
            disabled={!current || busy}
            onClick={() => void persist("delete")}
          >
            Delete
          </Button>
        </div>
      </details>
      {message && <p role="status">{message}</p>}
    </section>
  );
}

type Batch = {
  id: string;
  created: string;
  total: number;
  completed: number;
  excluded: number;
  configuration: Plan;
  excluded_tests: Candidate[];
  jobs: {
    id: string;
    choice: number;
    state: string;
    cancel_requested_at?: string;
    evidence?: string;
    failure_classification?: string;
    request: BacktestRunRequest;
    progress?: { stage?: string; bars?: number; total_bars?: number };
  }[];
};

export function BacktestBatches({
  open,
  selected,
  load,
}: {
  open: (evidence: string) => void;
  selected?: string;
  load: (plan: Plan) => void;
}) {
  const [batches, list] = useState<Batch[]>([]);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const rows = await apiRequest<Batch[]>(
          "/backtesting/batches",
          undefined,
          "Backtest activity unavailable.",
        );
        if (live && Array.isArray(rows)) {
          list(rows);
          fail("");
        }
      } catch (err) {
        if (live) fail((err as Error).message);
      } finally {
        if (live) timer = setTimeout(() => void refresh(), 3000);
      }
    }
    void refresh();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [selected]);

  const actions = useRef(new Map<string, string>());
  async function runAction(path: string, body: object = {}) {
    if (busy) return;
    const signature = path + JSON.stringify(body);
    let id = actions.current.get(signature);
    if (!id) {
      id = crypto.randomUUID();
      actions.current.set(signature, id);
    }
    wait(true);
    try {
      await post(path, body, id);
      actions.current.delete(signature);
      fail("");
    } catch (error) {
      fail((error as Error).message);
    } finally {
      wait(false);
    }
  }

  async function stop(path: string) {
    if (busy) return;
    wait(true);
    try {
      await post(path, {});
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }

  return (
    <section className="space-y-2" aria-label="Backtest batch activities">
      <h3 className="font-medium">Backtest batches</h3>
      {error && <p role="alert">{error}</p>}
      {batches.map((batch) => (
        <details key={batch.id} open={batch.id === selected || undefined}>
          <summary>
            {marketTime(batch.created)} · {batch.completed} completed of{" "}
            {batch.total} proposed · {batch.excluded} excluded
          </summary>
          <button type="button" onClick={() => load(batch.configuration)}>
            Load batch settings
          </button>
          {batch.jobs.some((job) =>
            ["QUEUED", "RUNNING"].includes(job.state),
          ) && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void stop("/backtesting/batches/" + batch.id + "/stop")
              }
            >
              Stop batch
            </button>
          )}
          {batch.jobs.map((job) => (
            <div key={job.id} className="space-x-2">
              <span>
                Test {job.choice + 1} ·{" "}
                {job.cancel_requested_at && job.state === "RUNNING"
                  ? "Stopping"
                  : job.state}
                {job.progress?.stage ? " · " + job.progress.stage : ""}
                {job.progress?.total_bars
                  ? " · " + job.progress.bars + "/" + job.progress.total_bars
                  : ""}
              </span>
              {job.failure_classification && (
                <span>{job.failure_classification.replaceAll("_", " ")}</span>
              )}
              {job.evidence && job.state === "SUCCEEDED" && (
                <>
                  <button type="button" onClick={() => open(job.evidence!)}>
                    Open saved outcome
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      load({
                        study: batch.configuration.study,
                        tests: [job.request],
                      })
                    }
                  >
                    Load test settings
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void runAction(
                        "/backtesting/batches/" +
                          batch.id +
                          "/reproduce/" +
                          job.choice,
                      )
                    }
                  >
                    Reproduce exact test
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      const name = window
                        .prompt("Name this set of effective parameters")
                        ?.trim();
                      if (name)
                        void runAction(
                          "/backtesting/results/" +
                            job.evidence +
                            "/parameter-set",
                          { name },
                        );
                    }}
                  >
                    Save effective parameters
                  </button>
                </>
              )}
              {["QUEUED", "RUNNING"].includes(job.state) &&
                !job.cancel_requested_at && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void stop("/activities/jobs/" + job.id + "/cancel")
                    }
                  >
                    Stop test
                  </button>
                )}
              {["FAILED", "CANCELLED", "INTERRUPTED"].includes(job.state) && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void stop("/activities/jobs/" + job.id + "/retry")
                  }
                >
                  Retry original test
                </button>
              )}
            </div>
          ))}
          {batch.excluded_tests.map((item) => (
            <p key={item.id}>
              Excluded {item.symbol} ·{" "}
              {item.reason ?? "Ready test omitted from this submission"}
            </p>
          ))}
        </details>
      ))}
    </section>
  );
}
