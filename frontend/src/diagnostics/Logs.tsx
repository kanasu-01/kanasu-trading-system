import { useState, useEffect, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { apiRequest } from "@/api/apiClient";
import { date } from "./system";
import { type Result, levels, project, format } from "./records";

const mib = (n: number) => (n / 1048576).toFixed(2) + " MiB";
const fields = {
  q: "Message or error code",
  severity: "Severity",
  module: "Module",
  environment: "Environment",
  strategy: "Strategy",
  start: "From (UTC)",
  end: "Through (UTC)",
  activity: "Activity",
  request: "Request",
  incident: "Incident",
};
const options: Record<string, string[]> = {
  severity: levels,
  environment: ["System", "Backtesting", "WFA", "Paper Trading"],
};
const post = (body: object, method = "POST") => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export function Logs() {
  const [params] = useSearchParams();
  return (
    <LogView
      key={params.toString()}
      initial={Object.fromEntries(
        ["activity", "strategy", "environment", "request", "incident"].flatMap(
          (k) => (params.get(k) ? [[k, params.get(k)!]] : []),
        ),
      )}
    />
  );
}

function LogView({ initial }: { initial: Record<string, string> }) {
  const [query, filter] = useState(initial);
  const [data, display] = useState<Result>();
  const [selected, select] = useState<number[]>([]);
  const [before, page] = useState<number>();
  const [stale, fail] = useState(false);
  const [revision, refresh] = useState(0);
  const [feedback, notify] = useState("");
  const [busy, wait] = useState(false);
  const [formVersion, reset] = useState(0);
  const [last, checked] = useState(0);
  const records = data?.records ?? [];
  const chosen = records.filter((r) => selected.includes(r.id));
  function apply(next: Record<string, string>, cursor?: number) {
    filter(next);
    page(cursor);
    select([]);
    notify("");
    display(undefined);
    reset((n) => n + 1);
    fail(false);
  }
  useEffect(() => {
    let current = true;
    let timer: number;
    async function read() {
      try {
        const result = await apiRequest<Result>(
          "/system/logs",
          {
            signal: AbortSignal.timeout(12000),
            ...post({
              ...query,
              before,
              start: query.start ? Date.parse(query.start) / 1000 : undefined,
              end: query.end ? Date.parse(query.end) / 1000 + 86400 : undefined,
            }),
          },
          "Technical records unavailable.",
        );
        if (current) {
          display(result);
          fail(false);
          checked(Date.now() / 1000);
          select((ids) =>
            ids.filter((id) => result.records.some((r) => r.id === id)),
          );
        }
      } catch {
        if (current) fail(true);
      } finally {
        if (current) timer = window.setTimeout(read, 10000);
      }
    }
    void read();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [query, before, revision]);
  async function update(path: string, body?: object) {
    wait(true);
    notify("");
    try {
      await apiRequest(
        path,
        body ? post(body, "PUT") : { method: "POST" },
        "Update unconfirmed. Check the current settings.",
      );
      notify(
        body
          ? "Settings saved."
          : "Acknowledged. Recovery checks and restrictions remain in effect.",
      );
      refresh((n) => n + 1);
    } catch (e) {
      notify((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function share(kind: string) {
    try {
      const output = format(chosen, kind);
      if (kind === "copy") {
        await navigator.clipboard.writeText(output);
        notify("Diagnostics copied.");
        return;
      }
      const a = document.createElement("a");
      a.href = URL.createObjectURL(
        new Blob([output], { type: "text/plain;charset=utf-8" }),
      );
      a.download = "kanasu-diagnostics." + kind;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch {
      notify("Unable to copy or export. Check browser permissions.");
    }
  }
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    if (
      !confirm(
        "Apply retention and storage limits? Older technical records may be permanently removed.",
      )
    )
      return;
    void update("/system/settings", {
      days: Object.fromEntries(levels.map((l) => [l, Number(form.get(l))])),
      capacity: Number(form.get("capacity")),
      debug_module: form.get("module"),
      minutes: Number(form.get("minutes")),
    });
  }
  const storage = data?.storage;
  const inputs = Object.entries(fields).map(([key, label]) => (
    <label key={key}>
      {label}
      {options[key] ? (
        <select name={key} defaultValue={query[key] ?? ""}>
          <option value="">All</option>
          {options[key].map((o) => (
            <option key={o}>{o}</option>
          ))}
        </select>
      ) : (
        <input
          maxLength={160}
          type={["start", "end"].includes(key) ? "date" : "search"}
          name={key}
          defaultValue={query[key] ?? ""}
        />
      )}
    </label>
  ));
  return (
    <>
      <div className="actions">
        <button onClick={() => refresh((n) => n + 1)}>Refresh logs</button>
        Auto-refresh every 10 seconds · Last read {date(last)}
      </div>
      {stale && (
        <p role="alert">
          Technical logs unavailable. Displayed records may be outdated. Check
          storage and retry.
        </p>
      )}
      {feedback && <p role="status">{feedback}</p>}
      {storage && data && (
        <>
          {(storage.low ||
            storage.evicted ||
            data.failed ||
            !!data.dropped) && (
            <p role="alert">
              {storage.low && "Low log space. "}
              {data.failed && "Logging interrupted. "}
              {storage.evicted && "Older records removed at capacity. "}
              {data.dropped} records missed since startup. Check storage.
            </p>
          )}
          <div className="summary-grid">
            <section className="summary-panel">
              <details>
                <summary>
                  Storage &amp; retention · {mib(storage.bytes)} of{" "}
                  {storage.capacity} MiB
                </summary>
                <p>
                  {mib(storage.free)} disk space available. Retained records by
                  severity, oldest to newest. Records outside this coverage may
                  be unavailable.
                </p>
                <div className="coverage">
                  {levels.map((level) => {
                    const c = storage.coverage.find(
                      (row) => row.severity === level,
                    );
                    return (
                      <div key={level}>
                        <strong>{level}</strong> · {storage.days[level]} days ·{" "}
                        {c
                          ? c.records +
                            " records · " +
                            date(c.oldest) +
                            " – " +
                            date(c.newest)
                          : "No records"}
                      </div>
                    );
                  })}
                </div>
                <form onSubmit={save}>
                  <h2>Technical log settings</h2>
                  <div className="filters">
                    {levels.map((l) => (
                      <label key={l}>
                        {l} days
                        <input
                          name={l}
                          required
                          type="number"
                          min="1"
                          max="3650"
                          defaultValue={storage.days[l]}
                        />
                      </label>
                    ))}
                    <label>
                      Maximum MiB
                      <input
                        name="capacity"
                        type="number"
                        required
                        min="1"
                        max="4096"
                        defaultValue={storage.capacity}
                      />
                    </label>
                    <label>
                      DEBUG module
                      <input
                        name="module"
                        placeholder="Off · e.g. api"
                        defaultValue={Object.keys(data.debug)[0] ?? ""}
                      />
                    </label>
                    <label>
                      DEBUG minutes
                      <input
                        name="minutes"
                        type="number"
                        required
                        min="1"
                        max="60"
                        defaultValue="15"
                      />
                    </label>
                  </div>
                  <p>
                    INFO by default. Leave the module blank to disable DEBUG.{" "}
                    {Object.entries(data.debug).map(
                      ([k, t]) => k + " active until " + date(t),
                    )}
                  </p>
                  <button className="primary" disabled={busy}>
                    Apply settings
                  </button>
                </form>
              </details>
            </section>
            <section className="summary-panel">
              <details>
                <summary>Incidents · {data.incidents.length} recent</summary>
                <p>
                  Acknowledgement does not resolve an incident. Open the
                  associated records to review recovery checks and outcomes.
                </p>
                {data.incidents.map((i) => (
                  <article className="incident" key={i.id}>
                    <div>
                      <strong>
                        {i.status} {i.critical ? "· Critical" : ""}
                      </strong>
                      <div>{i.message}</div>
                      <small>
                        {i.id} · {date(i.updated)} {i.strategy} {i.activity}
                      </small>
                    </div>
                    <div className="actions">
                      <button onClick={() => apply({ incident: i.id })}>
                        Related logs
                      </button>
                      {i.acknowledged
                        ? "Acknowledged"
                        : i.status !== "Resolved" && (
                            <button
                              disabled={busy}
                              onClick={() =>
                                update(
                                  "/system/incidents/" + i.id + "/acknowledge",
                                )
                              }
                            >
                              Acknowledge
                            </button>
                          )}
                    </div>
                  </article>
                ))}
              </details>
            </section>
          </div>
        </>
      )}
      <section>
        <form
          key={formVersion}
          onSubmit={(e) => {
            e.preventDefault();
            const form = Object.fromEntries(
              new FormData(e.currentTarget),
            ) as Record<string, string>;
            if (form.start && form.end && form.start > form.end) {
              notify("Choose an end date on or after the start date.");
              return;
            }
            apply(form);
          }}
        >
          <h2>Technical logs</h2>
          <div className="filters quick-search">
            {inputs.slice(0, 2)}
            <details
              className="more-filters"
              open={Object.keys(query).some(
                (k) => k !== "q" && k !== "severity" && !!query[k],
              )}
            >
              <summary>More filters</summary>
              <div className="filters">{inputs.slice(2)}</div>
            </details>
          </div>
          <div className="actions">
            <button className="primary">Search</button>
            <button type="button" onClick={() => apply({})}>
              Clear filters
            </button>
          </div>
        </form>
        {data && (
          <>
            <p>
              {records.length
                ? records.length +
                  (records.length === 1 ? " record" : " records") +
                  " on this page · newest first"
                : "No retained records match. Check the filters and record coverage."}
            </p>
            <div className="actions">
              <label>
                <input
                  type="checkbox"
                  checked={!!records.length && records.length === chosen.length}
                  onChange={(e) =>
                    select(e.target.checked ? records.map((r) => r.id) : [])
                  }
                />{" "}
                Select page ({chosen.length})
              </label>
              {["copy", "txt", "csv", "json"].map((k) => (
                <button
                  disabled={!chosen.length}
                  key={k}
                  onClick={() => share(k)}
                >
                  {k === "copy"
                    ? "Copy Diagnostics"
                    : "Export " + k.toUpperCase()}
                </button>
              ))}
            </div>
            {records.map((r) => (
              <div className="record" key={r.id}>
                <input
                  aria-label={"Select log " + r.id}
                  type="checkbox"
                  checked={selected.includes(r.id)}
                  onChange={(e) =>
                    select(
                      e.target.checked
                        ? [...selected, r.id]
                        : selected.filter((n) => n !== r.id),
                    )
                  }
                />
                <details>
                  <summary>
                    <strong data-level={r.severity}>{r.severity}</strong> ·{" "}
                    {r.message}
                    <small>
                      {date(r.timestamp)} · {r.module} · {r.code}{" "}
                      {r.status && " · " + r.status}
                    </small>
                  </summary>
                  <dl>
                    {Object.entries(project(r))
                      .filter(([, v]) => v != null)
                      .map(([k, v]) => (
                        <div className="contents" key={k}>
                          <dt>{k}</dt>
                          <dd>{v}</dd>
                        </div>
                      ))}
                  </dl>
                  {r.incident && (
                    <div className="actions">
                      <button onClick={() => apply({ incident: r.incident! })}>
                        View incident records
                      </button>
                    </div>
                  )}
                </details>
              </div>
            ))}
            <div className="actions">
              {data.more && (
                <button onClick={() => apply(query, records.at(-1)?.id)}>
                  Older records
                </button>
              )}
              {before && (
                <button onClick={() => apply(query)}>Newest records</button>
              )}
            </div>
          </>
        )}
      </section>
    </>
  );
}
