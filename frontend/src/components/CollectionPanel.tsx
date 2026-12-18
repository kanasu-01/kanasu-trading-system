import { useState, useEffect, useImperativeHandle, type Ref } from "react";
import { apiRequest } from "@/api/apiClient";
import { marketTime } from "@/lib/display";
import { local, useMarket } from "./useMarket";
import { Facts } from "./MarketEvidence";
import type { Book, Saved } from "@/pages/MarketPage";

type Contracts = {
  rule: {
    underlying: string;
    kind: string;
    expiry: string;
    side?: string | null;
    date_of_expiry?: string | null;
  };
  neighbours: number;
  both: boolean;
  limit: number;
};
type Plan = {
  first: string;
  delay: number;
  intervals: string[];
  instruments: string[];
  group?: string | null;
  revision?: number | null;
  index?: string | null;
  contracts?: Contracts | null;
};
type Result = {
  instrument: string;
  session?: string;
  interval: string;
  expected: number;
  verified: number;
  status: string;
  access: string;
};
type Preview = {
  token: string;
  first_session?: string;
  requests: number;
  estimate: number;
  available: number;
  next_run?: string;
  selected: string[];
  results: Result[];
  warnings: string[];
  contracts: object;
  queued?: string[];
};
type Summary = {
  version: number;
  state: string;
  plan?: Plan;
  success?: string;
  next_run?: string;
  notice?: string;
  runs: {
    id: string;
    state: string;
    created: string;
    updated: string;
    note: string;
    index: number;
    tasks: object[];
    selection: Plan;
    collection: { reason: string };
  }[];
  checks: {
    at: string;
    reason: string;
    warnings: string[];
    results: Result[];
  }[];
};
type Row = {
  instrument: string;
  state: string;
  uses: string[];
  phase: string;
  confirmed: boolean;
  limit: number;
  latest?: {
    price: number;
    change?: number;
    percent?: number;
    exchange_time: string;
    received: string;
  };
  forming?: string;
  completed?: object;
};
type Live = {
  authentication: string;
  recent?: object[];
  restricted?: string[];
  connected: boolean;
  rows: Row[];
  errors: Record<string, string>;
  notice: string;
  capacity: number;
};
const post = <T,>(path: string, body: unknown) =>
  apiRequest<T>(
    "/market/" + path,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
    "Check market records, permissions and settings.",
  );
const toggle = (values: string[], key: string) =>
  values.includes(key) ? values.filter((v) => v !== key) : [...values, key];
const frames = ["1m", "1d", "3m", "5m", "10m", "15m", "30m", "1h"];
const indices = ["NIFTY 50", "NIFTY BANK", "SENSEX"];
const blank = (): Plan => ({
  first: local(new Date().toISOString()).slice(0, 10),
  delay: 30,
  intervals: ["1m", "1d"],
  instruments: [],
});
function Results({ rows }: { rows: Result[] }) {
  return (
    <ul>
      {rows.map((r, i) => (
        <li key={i}>
          <strong>
            {r.session} · {r.instrument} · {r.interval} · {r.status}
          </strong>{" "}
          · {r.verified} of {r.expected} verified · {r.access}
          <details>
            <summary>Intervals and checks</summary>
            <Facts value={r} />
          </details>
        </li>
      ))}
    </ul>
  );
}
function LiveView({ book }: { book?: Book }) {
  const [keys, watch] = useState<string[]>([]);
  const [depth, depthMode] = useState(false);
  const [live, set] = useState<Live>();
  const [error, report] = useState("");
  useEffect(() => {
    let active = true;
    const view = crypto.randomUUID();
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const data = await post<Live>("live", {
          view,
          instruments: keys,
          depth,
        });
        if (active) {
          set(data);
          report("");
        }
      } catch {
        if (active)
          report(
            "Server unavailable. Last observations are not current. Retrying…",
          );
      }
      if (active) timer = setTimeout(refresh, 5000);
    }
    void refresh();
    return () => {
      active = false;
      clearTimeout(timer);
      void post("live", { view, instruments: [] }).catch(() => {});
    };
  }, [keys, depth]);
  return (
    <section>
      <h2>Indian Markets</h2>
      <p>
        Watch a verified listing while this panel is open. Closing the panel
        releases only this view.
      </p>
      <label>
        Watch instrument
        <select value="" onChange={(e) => watch([...keys, e.target.value])}>
          <option value="" disabled>
            Choose an instrument
          </option>
          {book?.items
            .filter((i) => !keys.includes(i.id))
            .map((i) => (
              <option key={i.id} value={i.id}>
                {i.name} · {i.exchange} · {i.id}
              </option>
            ))}
        </select>
      </label>
      <label>
        <input
          type="checkbox"
          checked={depth}
          onChange={() => depthMode(!depth)}
        />{" "}
        Request best bid and ask where authorized
      </label>
      <div className="tools">
        {keys.map((k) => (
          <button key={k} onClick={() => watch(toggle(keys, k))}>
            Stop watching {k}
          </button>
        ))}
      </div>
      <p role="status">
        {error ||
          (live
            ? live.authentication +
              " · " +
              (live.connected ? "Connected" : "Disconnected") +
              " · Capacity " +
              live.capacity
            : "Checking provider…")}
      </p>
      <p>{live?.notice}</p>
      {live?.restricted?.length ? (
        <p role="alert">
          Current valuation incomplete. Check simulated positions for{" "}
          {live.restricted.join(", ")}.
        </p>
      ) : null}
      <details>
        <summary>Recent connection and recovery events</summary>
        <Facts value={live?.recent} />
      </details>
      {Object.entries(live?.errors ?? {}).map(([k, v]) => (
        <p key={k}>
          {k} · {v}
        </p>
      ))}
      {live?.rows?.map((r, i) => (
        <article key={i}>
          <h3>
            {book?.items.find((item) => item.id === r.instrument)?.name} ·{" "}
            {r.instrument} · {error ? "Unknown" : r.state}
          </h3>
          <p>
            {r.phase} · {r.uses.join(", ")} ·{" "}
            {r.confirmed && !error
              ? "Subscription confirmed"
              : "Awaiting confirmation"}{" "}
            · Freshness limit {r.limit} s
          </p>
          <p>
            {book?.items.find((item) => item.id === r.instrument)?.exchange} ·{" "}
            {r.state === "Receiving" && !error
              ? "Current"
              : "Last verified · not current"}
          </p>
          <strong>{r.latest?.price ?? "Unavailable"}</strong> · Change{" "}
          {r.latest?.change ?? "Unavailable"} (
          {r.latest?.percent == null ? "Unavailable" : r.latest.percent + "%"})
          <p>
            Exchange {marketTime(r.latest?.exchange_time)} · Received{" "}
            {marketTime(r.latest?.received)}
          </p>
          <details>
            <summary>Quote fields and candles</summary>
            <Facts
              value={{
                quote: r.latest,
                forming_from: r.forming,
                last_completed: r.completed,
              }}
            />
          </details>
        </article>
      ))}
    </section>
  );
}
export type PlanHandle = { save: () => Promise<boolean>; discard: () => void };
export function CollectionPanel({
  indianMarkets=false,
  book,
  groups,
  mark,
  ref,
}: {
  book?: Book;
  groups: Saved[];
  indianMarkets?:boolean;
  mark: (v: boolean) => void;
  ref: Ref<PlanHandle>;
}) {
  const [revision, reload] = useState(0);
  const { data, status } = useMarket<Summary>("/market/collection", revision);
  const [draft, edit] = useState<Plan>();
  const [version, setVersion] = useState<number>();
  const [initial] = useState(blank);
  const plan = draft ?? data?.plan ?? initial;
  const [preview, show] = useState<Preview>();
  const [busy, wait] = useState(false);
  const [note, notify] = useState("");
  const [opened, open] = useState(indianMarkets);
  function change(p: Partial<Plan>) {
    if (!draft) setVersion(data?.version);
    edit({ ...plan, ...p });
    show(undefined);
    notify("");
    mark(true);
  }
  function discard() {
    edit(undefined);
    show(undefined);
    setVersion(undefined);
    mark(false);
  }
  async function perform(action: string) {
    if (!data || busy) return false;
    wait(true);
    try {
      const args = { version: version ?? data.version, plan };
      if (action === "save" && !preview) {
        const result = await post<Preview>("collection", {
          ...args,
          action: "preview",
        });
        show(result);
        notify("Review the preview before saving.");
        return false;
      }
      const result = await post<Preview>("collection", {
        ...args,
        action,
        token: preview?.token,
      });
      if (action === "preview") {
        show(result);
        notify("Preview only. No requests sent to the provider.");
      } else if (action === "collect") {
        show(result);
        notify(
          (result.queued?.length ?? 0) +
            " manual jobs queued. See Acquisition for controls.",
        );
        reload((n) => n + 1);
      } else {
        if (draft && ["suspend", "resume", "disable"].includes(action)) {
          setVersion(data.version + 1);
          show(undefined);
        } else discard();
        reload((n) => n + 1);
        notify("Collection settings saved.");
      }
      return true;
    } catch (e) {
      notify((e as Error).message);
      return false;
    } finally {
      wait(false);
    }
  }
  useImperativeHandle(ref, () => ({
    save: () => {
      if (data?.state !== "disabled") {
        notify(
          "Review your changes and choose whether to enable or disable the saved schedule before leaving.",
        );
        return Promise.resolve(false);
      }
      return perform("save");
    },
    discard,
  }));
  const c = plan.contracts;
  const isOption = c?.rule.kind === "Option";
  const update = (delta: Partial<Contracts>) =>
    c && change({ contracts: { ...c, ...delta } });
  return (
    <>
      <details>
        <summary>Automatic Collection</summary>
        <section>
          <h2>Daily history · Angel One</h2>
          {status}
          <p role="status">{note}</p>
          {data && (
            <>
              <p>
                <strong>
                  {data.state} · Revision {data.version}
                </strong>{" "}
                · Next run {marketTime(data.next_run)} · Last completed job{" "}
                {marketTime(data.success)}
              </p>
              <p>{data.notice}</p>
              <fieldset disabled={busy}>
                <div className="tools">
                  <button onClick={() => reload((n) => n + 1)}>
                    Refresh schedule
                  </button>
                  {data.state === "enabled" && (
                    <button onClick={() => perform("suspend")}>Suspend</button>
                  )}
                  {data.state === "suspended" && (
                    <button onClick={() => perform("resume")}>
                      Resume schedule
                    </button>
                  )}
                  {data.state !== "disabled" && (
                    <button onClick={() => perform("disable")}>
                      Disable collection
                    </button>
                  )}
                </div>
                <p>
                  Suspending or disabling stops new automatic requests. Verified
                  records remain. Use Acquisition to pause or cancel individual
                  jobs.
                </p>
                <div className="fields">
                  <label>
                    First collection date
                    <input
                      type="date"
                      value={plan.first}
                      onChange={(e) => change({ first: e.target.value })}
                    />
                  </label>
                  <label>
                    Minutes after close
                    <input
                      type="number"
                      min="0"
                      max="720"
                      value={plan.delay}
                      onChange={(e) => change({ delay: +e.target.value })}
                    />
                  </label>
                  <label>
                    Add listing
                    <select
                      value=""
                      onChange={(e) =>
                        change({
                          instruments: [...plan.instruments, e.target.value],
                        })
                      }
                    >
                      <option disabled value="">
                        Choose a listing
                      </option>
                      {book?.items
                        .filter((i) => !plan.instruments.includes(i.id))
                        .map((i) => (
                          <option key={i.id} value={i.id}>
                            {i.symbol} · {i.id}
                          </option>
                        ))}
                    </select>
                  </label>
                  <label>
                    Saved group
                    <select
                      value={plan.group ?? ""}
                      onChange={(e) => {
                        const g = groups.find(
                          (r) => r.request.key === e.target.value,
                        );
                        change({
                          group: g?.request.key,
                          revision: g?.revision,
                        });
                      }}
                    >
                      <option value="">None</option>
                      {groups.map((g) => (
                        <option key={g.request.key} value={g.request.key}>
                          {g.request.name} · Revision {g.revision}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Index members by date
                    <select
                      value={plan.index ?? ""}
                      onChange={(e) =>
                        change({ index: e.target.value || null })
                      }
                    >
                      <option value="">None</option>
                      {indices.map((i) => (
                        <option key={i}>{i}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="tools">
                  {plan.instruments.map((k) => (
                    <button
                      key={k}
                      onClick={() =>
                        change({ instruments: toggle(plan.instruments, k) })
                      }
                    >
                      Remove {k}
                    </button>
                  ))}
                </div>
                {plan.group && (
                  <p>
                    Fixed group revision {plan.revision} · {plan.group}
                  </p>
                )}
                <p>
                  Minutes and daily candles are independent. Coarser history
                  cannot recover finer prices.
                </p>
                <div className="tools">
                  {frames.map((f) => (
                    <label key={f}>
                      <input
                        type="checkbox"
                        checked={plan.intervals.includes(f)}
                        onChange={() =>
                          change({ intervals: toggle(plan.intervals, f) })
                        }
                      />{" "}
                      {f}
                    </label>
                  ))}
                </div>
                <label>
                  Contract rule
                  <select
                    value={c?.rule.kind ?? ""}
                    onChange={(e) => {
                      const kind = e.target.value;
                      change({
                        contracts: kind
                          ? {
                              rule: {
                                kind,
                                underlying: "",
                                expiry:
                                  kind === "Option" ? "Nearest" : "Near month",
                                side: kind === "Option" ? "Call" : null,
                              },
                              neighbours: 0,
                              both: false,
                              limit: 20,
                            }
                          : null,
                      });
                    }}
                  >
                    <option value="">None</option>
                    <option>Future</option>
                    <option>Option</option>
                  </select>
                </label>
                {c && (
                  <>
                    <div className="fields">
                      <label>
                        Rule underlying
                        <select
                          value={c.rule.underlying}
                          onChange={(e) =>
                            update({
                              rule: { ...c.rule, underlying: e.target.value },
                            })
                          }
                        >
                          <option disabled value="">
                            Choose underlying
                          </option>
                          {book?.items
                            .filter((i) => !i.underlying)
                            .map((i) => (
                              <option key={i.id} value={i.id}>
                                {i.id}
                              </option>
                            ))}
                        </select>
                      </label>
                      <label>
                        Expiry selection
                        <select
                          value={c.rule.expiry}
                          onChange={(e) =>
                            update({
                              rule: {
                                ...c.rule,
                                expiry: e.target.value,
                                date_of_expiry: null,
                              },
                            })
                          }
                        >
                          {(isOption
                            ? [
                                "Nearest",
                                "Current weekly",
                                "Next weekly",
                                "Current monthly",
                                "Next monthly",
                                "Fixed",
                              ]
                            : ["Near month", "Next month", "Far month", "Fixed"]
                          ).map((v) => (
                            <option key={v}>{v}</option>
                          ))}
                        </select>
                      </label>
                      {c.rule.expiry === "Fixed" && (
                        <label>
                          Fixed expiry date
                          <input
                            type="date"
                            value={c.rule.date_of_expiry ?? ""}
                            onChange={(e) =>
                              update({
                                rule: {
                                  ...c.rule,
                                  date_of_expiry: e.target.value,
                                },
                              })
                            }
                          />
                        </label>
                      )}
                      {isOption && (
                        <>
                          <label>
                            Option types
                            <select
                              value={c.both ? "Both" : (c.rule.side ?? "Call")}
                              onChange={(e) =>
                                update({
                                  both: e.target.value === "Both",
                                  rule: {
                                    ...c.rule,
                                    side:
                                      e.target.value === "Put" ? "Put" : "Call",
                                  },
                                })
                              }
                            >
                              <option>Call</option>
                              <option>Put</option>
                              <option>Both</option>
                            </select>
                          </label>
                          <label>
                            Listed strikes each side of ATM
                            <input
                              type="number"
                              min="0"
                              max="20"
                              value={c.neighbours}
                              onChange={(e) =>
                                update({ neighbours: +e.target.value })
                              }
                            />
                          </label>
                        </>
                      )}
                      <label>
                        Contract limit
                        <input
                          type="number"
                          min="1"
                          max="100"
                          value={c.limit}
                          onChange={(e) => update({ limit: +e.target.value })}
                        />
                      </label>
                    </div>
                    {isOption && (
                      <p>
                        ATM is the nearest listed strike, choosing the higher
                        strike on a tie. Intraday movement can add contracts up
                        to the limit.
                      </p>
                    )}
                  </>
                )}
                <div className="tools">
                  <button onClick={() => perform("preview")}>
                    Preview collection
                  </button>
                  {draft && (
                    <button onClick={discard}>Discard plan edits</button>
                  )}
                </div>
                {preview && (
                  <article>
                    <h3>Collection preview</h3>
                    <p>
                      First applicable session{" "}
                      {preview.first_session ?? "Unknown"} ·{" "}
                      {preview.selected.join(", ")} · Next due{" "}
                      {marketTime(preview.next_run)}
                    </p>
                    <p>
                      {preview.requests} eligible requests · Rough storage
                      estimate {preview.estimate.toLocaleString("en-IN")} bytes
                      before backups ·{" "}
                      {preview.available.toLocaleString("en-IN")} bytes
                      available
                    </p>
                    {preview.warnings.map((w) => (
                      <p key={w}>{w}</p>
                    ))}
                    <Facts value={preview.contracts} />
                    <Results rows={preview.results} />
                    <p>
                      Saving replaces the previous schedule. A manual run only
                      collects completed periods and leaves the schedule
                      unchanged.
                    </p>
                    <div className="tools">
                      <button onClick={() => perform("save")}>
                        Save disabled
                      </button>
                      <button
                        className="primary"
                        onClick={() => perform("enable")}
                      >
                        Save and enable
                      </button>
                      <button onClick={() => perform("collect")}>
                        Collect now
                      </button>
                    </div>
                  </article>
                )}
              </fieldset>
              <h3>Recent checks and runs</h3>
              {!data.checks?.length && !data.runs?.length && (
                <p>No collection runs recorded.</p>
              )}
              {data.checks?.map((r, i) => (
                <details key={i}>
                  <summary>
                    {marketTime(r.at)} · {r.reason}
                  </summary>
                  <p>{r.warnings.join(" · ")}</p>
                  <Results rows={r.results} />
                </details>
              ))}
              {data.runs?.map((r) => (
                <details key={r.id}>
                  <summary>
                    {marketTime(r.created)} · {r.collection.reason} · {r.state}{" "}
                    · {r.index}/{r.tasks.length}
                  </summary>
                  <p>{r.note}</p>
                  <Facts value={r} />
                </details>
              ))}
            </>
          )}
        </section>
      </details>
      <details open={opened} onToggle={(e) => open(e.currentTarget.open)}>
        <summary>Live Data · Indian Markets</summary>
        {opened && <LiveView book={book} />}
      </details>
    </>
  );
}
