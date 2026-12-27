import { useState, useMemo, useRef, useContext } from "react";
import { Link } from "react-router-dom";
import { SessionContext } from "@/auth/session";
import type { BacktestTrade } from "@/types/backtest";
import type { BarRecord } from "@/types/BarRecord";
import type { PaperTradingSnapshot } from "@/types/paperTrading";
import { marketTime } from "@/lib/display";
import {
  MarketSearch,
  Options,
  type Catalogue,
  type Listing,
} from "./MarketSearch";
import { useMarket } from "./useMarket";
import { Facts } from "./MarketEvidence";
import { Controls } from "@/chart/Controls";
import { lazy, Suspense } from "react";
const Plot = lazy(() =>
  import("@/chart/Plot").then((m) => ({ default: m.Plot })),
);
import { Inspection } from "@/chart/Inspection";
import { useProjection } from "@/chart/useProjection";
import { toUnixSeconds as unix } from "@/chart/utils/time";
import {
  standard,
  intervals,
  kinds,
  send,
  annotate,
  nativeReplay,
  withEvidence,
  fmt,
  catalogue,
  type Style,
  type Preferences,
  type Mode,
  type Archive,
  type Projection,
} from "@/chart/model";
import "@/chart/chart.css";

import { post, type Draft } from "@/strategies/model";
type Insight = {
  direction: string;
  conditions: Record<
    string,
    {
      rule: string;
      result: boolean | null;
      inputs: (number | boolean | null)[];
    }
  >;
};
type Props = {
  draft?: Draft;
  mode?: Mode;
  result?: string;
  trades?: BacktestTrade[];
  records?: BarRecord[];
  cursor?: number;
  timezone?: string;
  timeframe?: string;
  symbol?: string;
  paper?: PaperTradingSnapshot;
  listing?: string;
};
type Saved = { version: number; values: Partial<Preferences> };
const empty: Saved = { version: 0, values: {} };
const identity = (item: Listing) =>
  [item.exchange, item.symbol, item.expiry, item.strike, item.side, item.id]
    .filter(Boolean)
    .join(" · ");

export function CandleChart(props: Props) {
  const auth = useContext(SessionContext);
  const saved = useMarket<Saved>(auth?.owner ? "/inputs/charts" : "");
  if (saved.status) return saved.status;
  return <Workspace {...props} saved={saved.data ?? empty} />;
}

function Workspace({
  draft,
  mode = "Replay",
  records,
  trades,
  cursor = 0,
  result,
  timeframe,
  symbol = "",
  saved,
  paper,
  listing,
}: Props & { saved: Saved }) {
  const recorded = mode === "Replay" || mode === "Backtest";
  const original = useMemo(() => standard(timeframe), [timeframe]);
  const [prefs, apply] = useState<Preferences>({
    views: {},
    templates: {},
    ...saved.values,
  });
  const version = useRef(saved.version);
  const queue = useRef(Promise.resolve());
  const [notice, tell] = useState("");
  const revision = useRef(0);
  const [expanded, expand] = useState(false);
  const [search, browse] = useState(false);
  const [live, switchMode] = useState(mode === "Paper");
  const [source, select] = useState("");
  const [start, from] = useState("");
  const [end, to] = useState("");
  const [limit, load] = useState(recorded ? 5000 : 500);
  const book = useMarket<Catalogue>(recorded ? "" : "/market?historical=true");
  const archive = useMarket<Archive[]>(recorded ? "" : "/market/charts");
  const instrument = listing ?? prefs.instrument;
  const item = book.data?.items
    ?.filter((i) => i.id === instrument)
    .sort((a, b) => b.start.localeCompare(a.start))[0];
  const style = prefs.views[mode] ?? prefs.defaults ?? original;
  const supported = style.studies.filter((s) =>
    Object.hasOwn(catalogue, s.name),
  );
  const visible =
    supported.length === style.studies.length
      ? style
      : { ...style, studies: supported };
  const chosen = Array.from(
    new Set(
      archive.data
        ?.filter((r) => r.instrument === instrument)
        .map((r) => r.source + " · " + r.basis),
    ),
  );
  const origin = source || chosen[0] || "angelone · raw";
  const [provider, basis] = origin.split(" · ");
  const lease = useMemo(
    () => (live && item ? crypto.randomUUID() : undefined),
    [live, item],
  );
  function save(next: Preferences) {
    apply(next);
    const change = ++revision.current;
    tell("Saving preferences…");
    queue.current = queue.current
      .then(async () => {
        const response = await send<{ version: number }>("/inputs/charts", {
          ...next,
          version: version.current,
        });
        version.current = response.version;
        if (change === revision.current) tell("");
      })
      .catch((e: Error) => tell("Chart changes are local. " + e.message));
  }
  function adjust(patch: Partial<Style>) {
    save({
      ...prefs,
      views: { ...prefs.views, [mode]: { ...visible, ...patch } },
    });
  }
  const query = {
    interval: style.interval,
    studies: supported.map(({ name, params, source }) => ({
      name,
      params,
      source,
    })),
    limit,
  };
  const native =
    mode === "Replay" && style.interval === timeframe && !supported.length;
  const projection = useProjection(
    recorded
      ? result
        ? { ...query, result, cursor: native ? 0 : cursor }
        : null
      : item && archive.data
        ? {
            ...query,
            instrument,
            live: lease,
            source: live ? "angelone" : provider,
            basis: live ? "raw" : basis,
            start: live ? undefined : start || undefined,
            end: live ? undefined : end || undefined,
          }
        : null,
    lease,
  );
  const { data, error } = projection;
  const rows = useMemo(() => {
    if (!data || !records) return data?.rows ?? [];
    if (native && timeframe)
      return nativeReplay(records, cursor, timeframe, limit);
    const prefix = records.slice(0, cursor + 1);
    return withEvidence(
      data.rows,
      trades && mode === "Backtest" ? annotate(prefix, trades) : prefix,
    );
  }, [data, records, trades, cursor, mode, native, timeframe, limit]);
  const detail = data?.detail;
  const last = rows.at(-1);
  const [hover, point] = useState<number>();
  const [focus, pick] = useState<number>();
  const [insight, showInsight] = useState<{
    key: string;
    data?: Insight;
    error?: string;
  }>();
  const at = focus ?? (last ? unix(last.start) : undefined);
  const request =
    draft && !live && at
      ? {
          body: draft,
          query: {
            instrument,
            source: provider,
            basis,
            start: start || undefined,
            end: end || undefined,
            interval: style.interval,
            limit,
          },
        }
      : null;
  const key = JSON.stringify([request, at]);
  async function inspectRules() {
    if (!request) return;
    try {
      showInsight({
        key,
        data: await post<Insight>("inspect?at=" + at, request),
      });
    } catch (e) {
      showInsight({ key, error: (e as Error).message });
    }
  }
  const unit = item?.kind === "Index" ? "Points" : "INR";
  const missing =
    rows.some((r) => r.breakBefore || r.state === "Incomplete") ||
    detail?.gaps?.length ||
    detail?.disputed?.length;
  const recoverStart =
    start ||
    detail?.from_date ||
    archive.data?.find((d) => d.instrument === instrument)?.first;
  const recoverEnd =
    end ||
    detail?.to_date ||
    archive.data?.find((d) => d.instrument === instrument)?.last;
  return (
    <section
      aria-label={recorded ? "Recorded price chart" : "Market price chart"}
      className={"market price-view " + (expanded ? "expanded" : "")}
      onKeyDown={(e) => {
        if (e.key === "Escape") expand(false);
      }}
    >
      <div className="tools">
        <strong>
          {recorded
            ? symbol +
              " · " +
              (mode === "Replay" ? "Replay" : "Historical Backtest") +
              " · recorded " +
              timeframe
            : item
              ? identity(item)
              : "Price chart"}
        </strong>
        <button aria-pressed={expanded} onClick={() => expand(!expanded)}>
          {expanded ? "Return to workspace" : "Expand chart"}
        </button>
        {mode === "Market" && (
          <button onClick={() => browse(!search)}>
            Choose chart instrument
          </button>
        )}
      </div>
      {mode === "Market" && (search || !instrument) && (
        <MarketSearch
          book={book.data}
          status={book.status}
          action={(i) => (
            <button
              onClick={() => {
                save({ ...prefs, instrument: i.id });
                browse(false);
                select("");
                from("");
                to("");
                pick(undefined);
                load(500);
              }}
            >
              Chart {i.symbol}
            </button>
          )}
        />
      )}
      {!recorded &&
        instrument &&
        !item &&
        (book.status ?? (
          <p role="alert">
            Saved instrument {instrument} unavailable. Check its historical
            listing.
          </p>
        ))}
      {notice && (
        <p role="status">
          {notice}
          {notice.startsWith("Chart changes") && (
            <button onClick={() => save(prefs)}>Retry save</button>
          )}
        </p>
      )}
      {supported.length !== style.studies.length && (
        <p role="alert">
          Unsupported saved indicators were omitted. Check your template.
        </p>
      )}
      <div className="fields">
        {!recorded && (
          <Options
            name="Chart mode"
            values={["Historical", "Live market"]}
            current={live ? "Live market" : "Historical"}
            onChange={(v) => switchMode(v === "Live market")}
          />
        )}
        <Options
          name="Chart type"
          values={[...kinds]}
          current={style.kind}
          onChange={(kind) => adjust({ kind: kind as Style["kind"] })}
        />
        <Options
          name="Chart interval"
          values={intervals}
          current={style.interval}
          onChange={(interval) => adjust({ interval })}
        />
        {!recorded && !live && (
          <>
            <Options
              name="Source and basis"
              values={chosen.length ? chosen : [origin]}
              current={origin}
              onChange={select}
            />
            <label>
              Chart from
              <input
                type="date"
                value={start}
                onChange={(e) => from(e.target.value)}
              />
            </label>
            <label>
              Chart through
              <input
                type="date"
                value={end}
                onChange={(e) => to(e.target.value)}
              />
            </label>
          </>
        )}
      </div>
      <Controls
        mode={mode}
        initial={original}
        style={visible}
        adjust={adjust}
        recorded={recorded}
        prefs={prefs}
        save={save}
      />
      {archive.status}
      {error && (
        <p role="alert">
          {data ? "Interrupted · stale. " : "Unavailable. "}
          {error} <button onClick={projection.retry}>Retry chart</button>
        </p>
      )}
      {!data && !error && (item || result) && (
        <p role="status">Loading observations…</p>
      )}
      {detail && (
        <>
          <p>
            <strong>
              {error
                ? "Stale"
                : (detail.freshness ??
                  (mode === "Replay" ? "Replay" : "Historical"))}
            </strong>{" "}
            · {style.interval} · {detail.source} {detail.phase} ·{" "}
            {last
              ? marketTime(last.start) + " opening · " + last.state
              : "No usable candles"}{" "}
            {missing
              ? native
                ? " · Time gaps may include closed sessions or missing data"
                : " · Incomplete coverage"
              : ""}
          </p>
          {detail.quote && (
            <p>
              Last quote {fmt(detail.quote.price)} {unit} ·{" "}
              {marketTime(detail.quote.exchange_time)} · received{" "}
              {marketTime(detail.quote.received)}
            </p>
          )}
          <details>
            <summary>Source, coverage and revisions</summary>
            <Facts value={detail} />
          </details>
        </>
      )}
      {!recorded && !live && item && (
        <Link
          to="/market#chart-history"
          state={{
            historyRequest: {
              instrument,
              symbol: item.symbol,
              source: provider,
              basis,
              interval: style.interval,
              start: recoverStart ? recoverStart + "T00:00" : "",
              end: recoverEnd ? recoverEnd + "T23:59" : "",
            },
          }}
        >
          Review gaps in Historical Data
        </Link>
      )}
      {(data?.more || (native && cursor + 1 > limit)) && (
        <button
          disabled={limit >= 50000}
          onClick={() => load(Math.min(50000, limit * 2))}
        >
          {limit >= 50000
            ? "Select earlier dates"
            : "Load earlier observations"}
        </button>
      )}
      {last && (
        <>
          {(style.volume ||
            style.studies.some((s) => s.name === "Volume MA" && s.visible)) &&
            !rows.some((r) => r.volume != null) && (
              <p>Volume unavailable for this selection.</p>
            )}
          {style.oi && !rows.some((r) => r.interest != null) && (
            <p>Open interest unavailable for this selection.</p>
          )}
          {paper?.active_position && (
            <p>
              {paper.strategy_name} · {paper.active_position.direction} ·{" "}
              {paper.active_position.quantity} at{" "}
              {fmt(paper.active_position.entry_price)} · Stop{" "}
              {fmt(paper.active_position.stop_price)} · Unrealized ₹
              {fmt(paper.unrealized_pnl)}
            </p>
          )}
          <Suspense fallback={<p>Loading chart…</p>}>
            <Plot
              rows={rows}
              style={visible}
              symbol={symbol}
              position={paper?.active_position}
              inspect={point}
              select={pick}
              expanded={expanded}
              resize={(sizes) => adjust({ sizes })}
            />
          </Suspense>
          {draft && !live && (
            <section>
              <button disabled={!request} onClick={inspectRules}>
                Check conditions at selected candle
              </button>
              {insight?.key === key && (
                <div aria-live="polite">
                  {insight.error && <p>{insight.error}</p>}
                  {insight.data && (
                    <>
                      <p>
                        {marketTime(new Date(at! * 1000).toISOString())} · Entry
                        conditions · {insight.data.direction}. Account inputs
                        and fills are unavailable in chart inspection.
                      </p>
                      {Object.entries(insight.data.conditions).map(
                        ([label, value]) => (
                          <p key={label}>
                            {label} · {value.rule} ·{" "}
                            {String(value.result ?? "Unavailable")} ·{" "}
                            {value.inputs
                              .map((x) => String(x ?? "Unavailable"))
                              .join(", ")}
                          </p>
                        ),
                      )}
                    </>
                  )}
                </div>
              )}
            </section>
          )}
          <Inspection
            key={String(instrument ?? result) + style.interval}
            beforeFees={Boolean(records?.[0]?.decision_snapshot.standalone)}
            rows={rows}
            style={visible}
            time={hover ?? focus}
            choose={pick}
            unit={unit}
          />
        </>
      )}
    </section>
  );
}

export function PaperChart({ paper }: { paper: PaperTradingSnapshot }) {
  const { data, status } = useMarket<{ market?: { execution: string } }>(
    "/market/evidence?result=" +
      encodeURIComponent("paper:" + paper.session_id),
  );
  return (
    status ??
    (data?.market?.execution ? (
      <CandleChart
        mode="Paper"
        listing={data.market.execution}
        paper={paper}
        symbol={paper.symbol}
      />
    ) : (
      <p>Chart unavailable without the original execution listing.</p>
    ))
  );
}

function IndexCard({ name, item }: { name: string; item?: Listing }) {
  const [view] = useState(() => crypto.randomUUID());
  const { data, error } = useProjection(
    item
      ? { instrument: item.id, live: view, interval: "1m", limit: 420 }
      : null,
    item ? view : undefined,
  );
  const quote = data?.detail.quote;
  const last = data?.rows.at(-1);
  const date = quote?.exchange_time ?? last?.start;
  const points = useMemo(() => dayRows(data, date), [data, date]);
  return (
    <article>
      <strong>
        {name} · {item?.exchange ?? (name === "SENSEX" ? "BSE" : "NSE")}
      </strong>
      <p>
        {fmt(quote?.price ?? last?.close)} points · {fmt(quote?.change)} (
        {fmt(quote?.percent)}%)
      </p>
      {points.length > 0 && (
        <Suspense fallback={<p>Loading chart…</p>}>
          <Plot
            rows={points}
            compact
            style={{ ...standard(), kind: "Area" }}
            symbol=""
            inspect={() => {}}
            select={() => {}}
            resize={() => {}}
            expanded={false}
          />
        </Suspense>
      )}
      <p>
        {error ? "Interrupted" : (data?.detail.freshness ?? "Unavailable")} ·{" "}
        {data?.detail.phase} {marketTime(date)}
      </p>
      {error && <p>{error}</p>}
    </article>
  );
}
function dayRows(data?: Projection, date?: string) {
  const day = (s: string) =>
    new Date(unix(s) * 1000 + 19800000).toISOString().slice(0, 10);
  return date
    ? (data?.rows.filter((r) => day(r.start) === day(date)) ?? [])
    : [];
}
export function IndianMarkets() {
  const { data, status } = useMarket<Catalogue>("/market");
  return (
    <section className="market">
      <h2>
        <Link to="/market" state={{ indianMarkets: true }}>
          Indian Markets
        </Link>
      </h2>
      {status}
      <div className="fields">
        {["NIFTY 50", "SENSEX", "NIFTY BANK"].map((name) => {
          const names: Record<string, string[]> = {
            "NIFTY 50": ["NIFTY 50", "NIFTY", "NIFTY50"],
            SENSEX: ["SENSEX", "BSE SENSEX", "S&P BSE SENSEX"],
            "NIFTY BANK": ["NIFTY BANK", "BANKNIFTY", "BANK NIFTY"],
          };
          const choices = data?.items?.filter(
            (i) =>
              i.kind === "Index" &&
              i.exchange === (name === "SENSEX" ? "BSE" : "NSE") &&
              [i.name, i.symbol].some((v) =>
                names[name].includes(v.toUpperCase()),
              ),
          );
          return (
            <IndexCard
              key={name}
              name={name}
              item={choices?.length === 1 ? choices[0] : undefined}
            />
          );
        })}
      </div>
    </section>
  );
}
