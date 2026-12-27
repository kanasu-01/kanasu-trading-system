import { useState, useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import { apiRequest } from "@/api/apiClient";
import type { Book } from "@/pages/MarketPage";
import { Facts } from "./MarketEvidence";
import { Options } from "./MarketSearch";
import { local, stamp, useMarket } from "./useMarket";

type Dataset = {
  instrument: string;
  source: string;
  basis: string;
  interval: string;
};
type Removal = {
  confirmation: string;
  allowed: boolean;
  affected: unknown[];
  consequence: string;
};
type Entry = Dataset & {
  name?: string;
  symbol?: string;
  exchange?: string;
  kind?: string;
  lifecycle?: string;
  expiry?: string;
  first: string;
  last: string;
  revision: number;
  bytes: number;
  count: number | null;
  last_verified: string | null;
  validation: string;
};
type Job = {
  id: string;
  state: string;
  index: number;
  tasks: unknown[];
  note: string;
};
type Inventory = {
  storage: { available: number; used: number; warning: boolean };
  datasets: Entry[];
  legacy?: unknown[];
  jobs: Job[];
  policy: string;
  template: string;
  calculated: number;
};
type Result = Dataset & {
  status: string;
  validation: string;
  access: string;
  verified: number;
  expected: number;
  bars: { bar: { close: string; start: string } }[];
};
type Proposal = { results: Result[]; tasks: unknown[]; token: string };
type Review = {
  accepted: number;
  duplicates: number;
  rejected: number;
  conflicts: number;
  confirmed: boolean;
  confirmation: string;
  backup?: string;
};
type Linked = {
  source?: string;
  basis?: string;
  instrument: string;
  symbol: string;
  interval: string;
  start: string;
  end: string;
};
const intervals = ["1m", "3m", "5m", "10m", "15m", "30m", "1h", "1d"];
const base = "/market/history";
const post = <T,>(path: string, body: unknown) =>
  apiRequest<T>(
    base + "/" + path,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
    "Check historical inputs and permissions.",
  );
function download(name: string, content: string) {
  const url = URL.createObjectURL(
    new Blob([content], { type: "text/csv;charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function Coverage({ row }: { row: Result }) {
  const { bars, ...detail } = row;
  const prices = bars.map((r) => Number(r.bar.close));
  const low = Math.min(...prices),
    span = Math.max(...prices) - low || 1;
  return (
    <article>
      <h3>
        {row.instrument} · {row.interval} · {row.status}
      </h3>
      <p>
        {row.verified} of {row.expected} observations verified ·{" "}
        {row.validation ?? "Not assessed"}
      </p>
      {row.expected > 0 && (
        <progress
          aria-label={row.instrument + " " + row.interval + " coverage"}
          max={row.expected}
          value={row.verified}
        />
      )}
      <p>{row.access}</p>
      <details>
        <summary>Gaps, exclusions and validation</summary>
        <Facts value={detail} />
      </details>
      {bars.length > 0 && (
        <details>
          <summary>Inspect candles · first {bars.length} openings</summary>
          <svg
            role="img"
            aria-label="Verified closing prices in observation order, excluding gaps"
            viewBox="0 0 400 100"
            width="100%"
          >
            {prices.map((price, i) => (
              <circle
                key={i}
                fill="currentColor"
                cx={4 + (i * 392) / Math.max(1, prices.length - 1)}
                cy={94 - ((price - low) / span) * 88}
                r="2"
              >
                <title>
                  {local(bars[i].bar.start)} IST · ₹{price}
                </title>
              </circle>
            ))}
          </svg>
          <p>Closing prices in observation order · missing intervals omitted</p>
          <Facts value={bars} />
        </details>
      )}
    </article>
  );
}
export function HistoryPanel({ refreshBook }: { refreshBook?: () => void }) {
  const location = useLocation();
  const linked = location.state?.historyRequest as Linked | undefined;
  return (
    <HistorySelection
      key={location.key}
      linked={linked}
      refreshBook={refreshBook}
    />
  );
}
function HistorySelection({
  linked,
  refreshBook,
}: {
  linked?: Linked;
  refreshBook?: () => void;
}) {
  const [open, toggle] = useState(Boolean(linked));
  useEffect(() => {
    if (linked?.source)
      document.getElementById("chart-history")?.scrollIntoView?.();
  }, [linked]);
  return (
    <section>
      <details
        id="chart-history"
        open={open}
        onToggle={(e) => toggle(e.currentTarget.open)}
      >
        <summary>Historical Data · Acquisition · Storage</summary>
        {open && <Workspace linked={linked} refreshBook={refreshBook} />}
      </details>
    </section>
  );
}
function Workspace({
  linked,
  refreshBook,
}: {
  linked?: Linked;
  refreshBook?: () => void;
}) {
  const [marked, mark] = useState<Dataset[]>([]);
  const [removal, reviewRemoval] = useState<Removal>();
  const [consent, accept] = useState(false);
  function changeRemoval(datasets: Dataset[]) {
    reviewRemoval(undefined);
    mark(datasets);
    accept(false);
  }
  const same = (x: Dataset, y: Dataset) =>
    x.instrument === y.instrument &&
    x.source === y.source &&
    x.basis === y.basis &&
    x.interval === y.interval;
  const [version, reload] = useState(0);
  const { data: book, status } = useMarket<Book>(
    "/market?historical=true",
    version,
  );
  const { data, status: pending } = useMarket<Inventory>(base, version);
  const backup = useMarket<unknown>("/system/backup", version);
  const [source, from] = useState(linked?.source || "angelone"),
    [basis, treatment] = useState(linked?.basis || "raw");
  const [selected, select] = useState<string[]>(
    linked?.instrument ? [linked.instrument] : [],
  );
  const [population, scope] = useState("Individual listings");
  const [frames, choose] = useState([linked?.interval || "1m"]);
  const [start, begin] = useState(linked?.start || ""),
    [end, finish] = useState(linked?.end || "");
  const [whole, dates] = useState(false);
  const [refresh, revisit] = useState(false);
  const [term, search] = useState(linked?.symbol || "");
  const [busy, wait] = useState(false),
    [note, notify] = useState("");
  const [proposal, show] = useState<Proposal>(),
    [id, identify] = useState("");
  const [files, upload] = useState<File[]>([]),
    [review, preview] = useState<Review>();
  const [zone, timezone] = useState("offset"),
    [boundary, edge] = useState("open");
  const [mapping, map] = useState(""),
    [correction, reason] = useState("");
  const [events, display] = useState<unknown>();
  const [sort, order] = useState("instrument"),
    [filter, find] = useState("");
  const [coverage, restrict] = useState(""),
    [validation, quality] = useState("");
  const active = data?.jobs.some((j) =>
    ["running", "queued"].includes(j.state),
  );
  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(() => reload((v) => v + 1), 3500);
    return () => clearTimeout(timer);
  }, [active, version]);
  function reset() {
    show(undefined);
    preview(undefined);
    display(undefined);
    notify("");
  }
  async function perform(action: () => Promise<void>) {
    wait(true);
    notify("");
    try {
      await action();
    } catch (error) {
      notify(
        error instanceof Error
          ? error.message
          : "Operation failed. Check storage and retry.",
      );
    } finally {
      wait(false);
    }
  }
  const items = book?.items ?? [];
  const visible = items.filter((i) =>
    [i.symbol, i.exchange, i.id, i.name, i.kind, i.expiry, i.side, i.strike]
      .join(" ")
      .toLowerCase()
      .includes(term.trim().toLowerCase()),
  );
  const groups =
    book?.records.filter(
      (r) => r.request.members.length && !r.request.deleted,
    ) ?? [];
  const group = groups.find(
    (r) => r.request.key + " · " + r.revision === population,
  );
  const one =
    population === "Individual listings" &&
    selected.length === 1 &&
    frames.length === 1;
  const dataset = {
    instrument: selected[0],
    interval: frames[0],
    source,
    basis,
  };
  const range = {
    start: stamp(whole ? start + "T00:00" : start),
    end:
      whole && end
        ? new Date(Date.parse(end + "T00:00+05:30") + 86400000).toISOString()
        : stamp(end),
  };
  const body = {
    ...range,
    source,
    basis,
    refresh,
    intervals: frames,
    ...(group
      ? { group: group.request.key, revision: group.revision }
      : population === "Individual listings"
        ? { instruments: selected }
        : { index: population }),
  };
  const ready = Boolean(
    start &&
    end &&
    frames.length &&
    (population !== "Individual listings" || selected.length),
  );
  function check() {
    return perform(async () => {
      reset();
      identify(crypto.randomUUID());
      show(await post<Proposal>("check", body));
    });
  }
  async function csv(confirm = false) {
    if (files.length > 8 || files.reduce((n, f) => n + f.size, 0) > 2000000)
      throw Error("Choose up to eight CSV files totalling 2 MB and one year.");
    const columns = Object.fromEntries(
      mapping
        .split(",")
        .filter(Boolean)
        .map((v) => v.split("=").map((t) => t.trim())),
    );
    const request = {
      ...range,
      dataset,
      files: await Promise.all(
        files.map(async (f) => ({
          name: f.name,
          content: new TextDecoder("utf-8", { fatal: true }).decode(
            await f.arrayBuffer(),
          ),
        })),
      ),
      columns,
      zone,
      boundary,
      unit: "INR",
      correction: correction || undefined,
      confirmation: confirm ? review?.confirmation : undefined,
    };
    const result = await post<Review>("import", request);
    preview(result);
    if (result.confirmed) {
      reload((n) => n + 1);
      show(await post<Proposal>("check", body));
      identify(crypto.randomUUID());
    }
  }
  return (
    <div className="history-work">
      {status}
      {pending}
      {linked && (
        <p>
          {linked.source
            ? "Chart history"
            : "Backtest signal and execution history"}{" "}
          · {linked.symbol} ·{" "}
          {linked.source ? (
            <a href="#instrument-chart">Return to chart</a>
          ) : (
            <Link to="/backtest">Return to Backtesting</Link>
          )}
        </p>
      )}
      <fieldset disabled={busy}>
        <h2>Historical Data</h2>
        <details>
          <summary>Verified historical reference and legacy records</summary>
          <p>
            Load the verified release configured on the server. Earlier versions
            are preserved. Legacy prices require an explicit link to the
            original listing and source.
          </p>
          <button
            onClick={() =>
              perform(async () => {
                const result = await post<{ state: string }>("reference", {});
                reset();
                reload((n) => n + 1);
                refreshBook?.();
                notify(result.state);
              })
            }
          >
            Check authorized reference release
          </button>
          <Facts value={book?.check} />
          <Facts value={data?.legacy ?? []} />
        </details>
        <div onChange={reset}>
          <div className="fields">
            <label>
              Population
              <select
                value={population}
                onChange={(e) => scope(e.target.value)}
              >
                {[
                  "Individual listings",
                  "NIFTY 50",
                  "NIFTY BANK",
                  "SENSEX",
                ].map((p) => (
                  <option key={p}>{p}</option>
                ))}
                {groups.map((r) => (
                  <option
                    key={r.request.key + r.revision}
                    value={r.request.key + " · " + r.revision}
                  >
                    {r.request.name} · revision {r.revision}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Original source
              <input value={source} onChange={(e) => from(e.target.value)} />
            </label>
            <Options
              name="Price basis"
              current={basis}
              values={["raw", "adjusted"]}
              onChange={treatment}
            />
          </div>
          {population === "Individual listings" && (
            <>
              <label>
                Search historical listings
                <input
                  placeholder="Symbol, identity, exchange or contract"
                  value={term}
                  onChange={(e) => search(e.target.value)}
                />
              </label>
              <div className="history-options">
                {visible.slice(0, 40).map((i) => (
                  <label key={i.id + i.start}>
                    <input
                      type="checkbox"
                      checked={selected.includes(i.id)}
                      onChange={(e) =>
                        select(
                          e.target.checked
                            ? [...selected, i.id]
                            : selected.filter((k) => k !== i.id),
                        )
                      }
                    />{" "}
                    {i.name} · {i.exchange} {i.kind} · {i.id} {i.expiry}{" "}
                    {i.strike} {i.side} · {i.status}
                  </label>
                ))}
              </div>
              <p>
                {selected.join(", ") || "Select one or more listings"} · Showing
                up to 40 matches
              </p>
            </>
          )}
          <div className="tools">
            {intervals.map((v) => (
              <label key={v}>
                <input
                  type="checkbox"
                  checked={frames.includes(v)}
                  onChange={(e) =>
                    choose(
                      e.target.checked
                        ? [...frames, v]
                        : frames.filter((f) => f !== v),
                    )
                  }
                />{" "}
                {v}
              </label>
            ))}
          </div>
          <label>
            <input
              type="checkbox"
              checked={whole}
              onChange={(e) => {
                dates(e.target.checked);
                begin("");
                finish("");
              }}
            />{" "}
            Whole dates including the last day
          </label>
          <div className="fields">
            <label>
              History start · IST
              <input
                type={whole ? "date" : "datetime-local"}
                value={start}
                onChange={(e) => begin(e.target.value)}
              />
            </label>
            <label>
              History end · {whole ? "inclusive" : "exclusive"} IST
              <input
                type={whole ? "date" : "datetime-local"}
                value={end}
                onChange={(e) => finish(e.target.value)}
              />
            </label>
          </div>
          <p>
            Times mark candle openings. Daily observations are collected
            separately. Source policy · {data?.policy}
          </p>
          <label>
            <input
              type="checkbox"
              checked={refresh}
              onChange={(e) => revisit(e.target.checked)}
            />{" "}
            Refresh stored periods for comparison
          </label>
        </div>
        <div className="tools">
          <button className="primary" disabled={!ready} onClick={check}>
            Check coverage
          </button>
          {one && (
            <button
              disabled={!ready}
              onClick={() =>
                perform(async () =>
                  display(await post("revisions", { ...range, dataset })),
                )
              }
            >
              Review past revisions
            </button>
          )}
        </div>
        {events !== undefined && <Facts value={events} />}
        {proposal && (
          <>
            <div className="fields">
              <Options
                name="Coverage"
                current={coverage}
                values={["", "Complete", "Partial", "Missing", "Not assessed"]}
                onChange={restrict}
              />
              <Options
                name="Validation"
                current={validation}
                values={["", "Verified", "Disputed", "Check", "Not assessed"]}
                onChange={quality}
              />
            </div>
            {proposal.results
              .filter(
                (r) =>
                  (!coverage || r.status === coverage) &&
                  (!validation || r.validation === validation),
              )
              .map((r, i) => (
                <Coverage key={i} row={r} />
              ))}
            <details>
              <summary>
                {proposal.tasks.length} proposed request periods
              </summary>
              <Facts value={proposal.tasks} />
            </details>
            <button
              className="primary"
              disabled={!proposal.tasks.length || data?.storage.warning}
              onClick={() =>
                perform(async () => {
                  await post(
                    "start?key=" + id + "&token=" + proposal.token,
                    body,
                  );
                  show(undefined);
                  reload((v) => v + 1);
                  notify("Acquisition queued. No research started.");
                })
              }
            >
              Authorize and start acquisition
            </button>
          </>
        )}
        <details>
          <summary>CSV import and export</summary>
          <p>
            Choose one listing and interval. Use up to eight UTF-8 CSV files
            totalling 2 MB. Prices must be in INR. Use ISO dates with 24-hour
            times. Server permissions apply.
          </p>
          <div className="tools">
            <button
              disabled={!data}
              onClick={() => download("history-template.csv", data!.template)}
            >
              Download CSV template
            </button>
            <button
              disabled={!ready || !one}
              onClick={() =>
                perform(async () =>
                  download(
                    "observations.csv",
                    (
                      await post<{ csv: string }>("export", {
                        ...range,
                        dataset,
                      })
                    ).csv,
                  ),
                )
              }
            >
              Export original candles
            </button>
          </div>
          <div className="fields" onChange={() => preview(undefined)}>
            <label>
              Authorized CSV files
              <input
                type="file"
                accept=".csv"
                multiple
                onChange={(e) => upload(Array.from(e.target.files || []))}
              />
            </label>
            <Options
              name="Timestamp zone"
              values={["offset", "IST", "UTC"]}
              current={zone}
              onChange={timezone}
            />
            <Options
              name="Timestamp boundary"
              values={["open", "close"]}
              current={boundary}
              onChange={edge}
            />
            <label>
              Column matches
              <input
                placeholder="timestamp=Time,close=Last"
                value={mapping}
                onChange={(e) => map(e.target.value)}
              />
            </label>
            <label>
              Verified correction only · evidence and reason
              <input
                value={correction}
                onChange={(e) => reason(e.target.value)}
              />
            </label>
          </div>
          <button
            disabled={!one || !ready || !files.length}
            onClick={() => perform(() => csv())}
          >
            Preview CSV
          </button>
          {review && (
            <article>
              <h3>
                {review.confirmed ? "Import result" : "Preview"} ·{" "}
                {review.accepted} accepted · {review.duplicates} skipped ·{" "}
                {review.conflicts} disputed · {review.rejected} rejected
              </h3>
              {!review.confirmed && (
                <button
                  className="primary"
                  onClick={() => perform(() => csv(true))}
                >
                  {correction
                    ? "Authorize verified correction"
                    : "Confirm import"}
                </button>
              )}
              <p>{review.backup}</p>
              <details>
                <summary>Samples, errors and coverage</summary>
                <Facts value={review} />
              </details>
            </article>
          )}
        </details>
        {note && <p role="alert">{note}</p>}
        <h2>Acquisition</h2>
        <p>
          Recheck coverage after work finishes. Pausing or cancelling keeps
          verified observations.
        </p>
        <button onClick={() => reload((n) => n + 1)}>
          Refresh activity and storage
        </button>
        {data?.jobs.map((j) => (
          <article key={j.id}>
            <h3>
              {j.state} · {j.index} of {j.tasks.length} periods checked
            </h3>
            <p>{j.note}</p>
            <div className="tools">
              {(["queued", "running"].includes(j.state)
                ? ["pause", "cancel"]
                : j.state === "paused"
                  ? ["resume", "cancel"]
                  : j.state === "completed"
                    ? []
                    : ["retry"]
              ).map((action) => (
                <button
                  key={action}
                  onClick={() =>
                    perform(async () => {
                      await post(
                        "control?key=" + j.id + "&action=" + action,
                        {},
                      );
                      reload((v) => v + 1);
                    })
                  }
                >
                  {action === "retry" ? "Retry remaining intervals" : action}
                </button>
              ))}
            </div>
            <details>
              <summary>Original request, outcomes and history</summary>
              <Facts value={j} />
            </details>
          </article>
        ))}
        <h2>Storage</h2>
        <details>
          <summary>Independent backup and restoration</summary>
          {backup.status ?? <Facts value={backup.data} />}
        </details>
        {data && (
          <>
            <p>
              {data.storage.used.toLocaleString()} bytes in historical storage ·{" "}
              {data.storage.available.toLocaleString()} bytes available
            </p>
            {data.storage.warning && (
              <p role="alert">Low storage. Free space before collecting.</p>
            )}
            <button
              onClick={() =>
                perform(async () => {
                  await post("clear", {});
                  reload((v) => v + 1);
                })
              }
            >
              Clear calculated copies ({data.calculated})
            </button>
            <div className="fields">
              <label>
                Filter datasets
                <input value={filter} onChange={(e) => find(e.target.value)} />
              </label>
              <Options
                name="Sort datasets"
                current={sort}
                values={[
                  "instrument",
                  "exchange",
                  "kind",
                  "validation",
                  "source",
                  "interval",
                  "first",
                  "last",
                ]}
                onChange={order}
              />
            </div>
            <details>
              <summary>
                Delete original history · {marked.length} selected
              </summary>
              <p>
                Select entire datasets below. Review affected versions and
                dependents before confirmation. Clearing calculated copies
                leaves originals in place.
              </p>
              <button
                disabled={!marked.length}
                onClick={() =>
                  perform(async () => {
                    accept(false);
                    reviewRemoval(
                      await post<Removal>("removal", { datasets: marked }),
                    );
                  })
                }
              >
                Review permanent deletion
              </button>
              {removal && (
                <article>
                  <p>{removal.consequence}</p>
                  <Facts value={removal.affected} />
                  {!removal.allowed ? (
                    <p role="alert">
                      Protected by active or saved work. No history was deleted.
                    </p>
                  ) : (
                    <>
                      <label>
                        <input
                          type="checkbox"
                          checked={consent}
                          onChange={(e) => accept(e.target.checked)}
                        />{" "}
                        I have reviewed all listed revisions and accept the
                        recovery consequences.
                      </label>
                      <button
                        disabled={!consent}
                        onClick={() =>
                          perform(async () => {
                            await post("removal", {
                              datasets: marked,
                              confirmation: removal.confirmation,
                            });
                            reset();
                            changeRemoval([]);
                            reload((n) => n + 1);
                            notify(
                              "Selected original history removed. Review backup retention and recheck coverage.",
                            );
                          })
                        }
                      >
                        Permanently delete reviewed history
                      </button>
                    </>
                  )}
                  <button onClick={() => changeRemoval([])}>
                    Cancel deletion
                  </button>
                </article>
              )}
            </details>
            {data.datasets
              .filter((d) =>
                Object.values(d)
                  .join(" ")
                  .toLowerCase()
                  .includes(filter.toLowerCase()),
              )
              .sort((a, b) =>
                String(a[sort as keyof Entry]).localeCompare(
                  String(b[sort as keyof Entry]),
                ),
              )
              .map((d) => (
                <article key={JSON.stringify(d)}>
                  <strong>
                    {d.instrument} · {d.interval} · {d.source} · {d.basis}
                  </strong>
                  <p>
                    {[
                      d.name,
                      d.symbol,
                      d.exchange,
                      d.kind,
                      d.lifecycle,
                      d.expiry,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                  <label>
                    <input
                      type="checkbox"
                      checked={marked.some((m) => same(d, m))}
                      onChange={(e) => {
                        const { instrument, interval, basis, source } = d;
                        changeRemoval(
                          e.target.checked
                            ? [
                                ...marked,
                                { instrument, interval, basis, source },
                              ]
                            : marked.filter((m) => !same(m, d)),
                        );
                      }}
                    />{" "}
                    Select {d.instrument} {d.interval} {d.source} {d.basis} for
                    deletion review
                  </label>
                  <p>
                    {d.first} – {d.last} · revision {d.revision} ·{" "}
                    {d.bytes.toLocaleString()} payload bytes ·{" "}
                    {d.count ?? "Unknown"} records · {d.validation}
                  </p>
                  <p>
                    Last verified observation stored ·{" "}
                    {d.last_verified
                      ? local(d.last_verified) + " IST"
                      : "Unknown"}
                  </p>
                  <button
                    onClick={() => {
                      reset();
                      select([d.instrument]);
                      scope("Individual listings");
                      choose([d.interval]);
                      from(d.source);
                      treatment(d.basis);
                      dates(true);
                      begin(d.first);
                      finish(d.last);
                      search(d.instrument);
                    }}
                  >
                    Select dataset
                  </button>
                </article>
              ))}
          </>
        )}
      </fieldset>
    </div>
  );
}
