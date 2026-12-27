import { useState } from "react";
import { marketTime } from "@/lib/display";
import {
  type Point,
  type Style,
  fmt,
  title,
  summary,
  catalogue,
} from "./model";
import { eventName } from "./geometry";
import { toUnixSeconds as unix } from "./utils/time";
import { Facts } from "@/components/MarketEvidence";

function readings(row: Point, style: Style) {
  return style.studies.map((s, i) =>
    s.visible ? (
      <div key={i}>
        <span
          style={{
            background: s.color,
            display: "inline-block",
            width: 10,
            height: 10,
          }}
        />{" "}
        {title(s)} ·{" "}
        {catalogue[s.name][3]
          .map((n, j) => n + " " + fmt(row.values[i]?.[j]))
          .join(" · ")}
      </div>
    ) : null,
  );
}
export function Inspection({
  rows,
  style,
  time,
  choose,
  unit,
  beforeFees = false,
}: {
  beforeFees?: boolean;
  rows: Point[];
  style: Style;
  time?: number;
  choose: (time: number) => void;
  unit: string;
}) {
  const [start, from] = useState("");
  const [end, to] = useState("");
  const [range, period] = useState(false);
  const [page, turn] = useState(0);
  const [table, openTable] = useState(false);
  if (!rows.length) return null;
  const at = rows.findIndex((r) => unix(r.start) === time);
  const current = at < 0 ? rows.length - 1 : at;
  const r = rows[current];
  const a = range
    ? Math.max(
        0,
        rows.findIndex((x) => x.start === start),
      )
    : current;
  const b = range ? rows.findIndex((x) => x.start === end) : current;
  const through = b < 0 ? rows.length - 1 : b;
  const s = a <= through ? summary(rows, a, through) : null;
  const offset = Math.min(page, Math.floor((rows.length - 1) / 50)) * 50;
  const subset = rows.slice(
    Math.max(0, rows.length - offset - 50),
    rows.length - offset,
  );
  return (
    <>
      <strong>
        {marketTime(r.start)} · {r.state} · {unit}
      </strong>
      <p>
        Open {fmt(r.open)} · High {fmt(r.high)} · Low {fmt(r.low)} · Close{" "}
        {fmt(r.close)} · Volume {fmt(r.volume)} · OI {fmt(r.interest)}
      </p>
      {readings(r, style)}
      {r.records?.map((bar, i) => (
        <div key={i}>
          {(style.fast || style.slow) && (
            <p>
              Recorded · {marketTime(bar.timestamp)}{" "}
              {style.fast &&
                " · Fast SMA " + fmt(bar.decision_snapshot.fast_sma)}{" "}
              {style.slow &&
                " · Slow SMA " + fmt(bar.decision_snapshot.slow_sma)}
            </p>
          )}
          {style.markers && bar.position_size !== 0 && (
            <p>
              Open quantity {fmt(bar.position_size)} · Entry ₹
              {fmt(bar.decision_snapshot.entry_price as number)} · Stop ₹
              {fmt(bar.decision_snapshot.stop_price as number)} · Unrealized ₹
              {fmt(bar.financials?.unrealized_pnl)}
            </p>
          )}
          {style.signals && bar.signal && (
            <p>
              {bar.strategy} · {bar.signal} signal · {marketTime(bar.timestamp)}
            </p>
          )}
          {style.markers &&
            bar.executions?.map((f, j) => (
              <article key={j}>
                <strong>
                  {eventName(f)} · {f.symbol} · {marketTime(f.timestamp)}
                </strong>
                <p>
                  {bar.strategy} · {f.event} · {f.quantity} at ₹{fmt(f.price)} ·
                  {beforeFees ? "Profit before fees" : "Net realized"} ₹
                  {fmt(f.net_pnl)} · Reason{" "}
                  {f.reason ??
                    (f.event === "TARGET_EXIT" ? "Take-profit" : f.event === "STOP_EXIT" ? "Stop-loss" : "Unavailable")}
                </p>
                <details>
                  <summary>Execution, levels and recorded decision</summary>
                  <Facts
                    value={{
                      ...f,
                      decision: bar.decision_snapshot,
                      unrealized: bar.financials?.unrealized_pnl,
                    }}
                  />
                </details>
              </article>
            ))}
        </div>
      ))}
      {style.studies.length > 0 && (
        <p>
          Added indicators · N/A indicates insufficient history, missing inputs
          or an undefined value. Session VWAP requires verified opening
          observations. Values on forming candles are provisional.
        </p>
      )}
      <details>
        <summary>Price change and selected period</summary>
        <label>
          <input
            type="checkbox"
            checked={range}
            onChange={(e) => period(e.target.checked)}
          />{" "}
          Select a period instead of one candle
        </label>
        {range && (
          <div className="fields">
            {["From candle", "Through candle"].map((label, i) => (
              <label key={label}>
                {label}
                <select
                  value={i ? rows[through].start : rows[a].start}
                  onChange={(e) => (i ? to : from)(e.target.value)}
                >
                  {rows.map((x) => (
                    <option key={x.start} value={x.start}>
                      {marketTime(x.start)}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
        )}
        {s ? (
          <>
            <p>
              {marketTime(rows[a].start)} through{" "}
              {marketTime(rows[through].start)} · candle openings
            </p>
            {s.incomplete && (
              <strong>Incomplete coverage. Partial observations only.</strong>
            )}
            {s.provisional && <strong>Provisional</strong>}
            <p>
              {unit} · Open {fmt(s.open)} · High {fmt(s.high)} · Low{" "}
              {fmt(s.low)} · Close {fmt(s.close)} · Range {fmt(s.range)}
            </p>
            <p>
              Price change from opening to close {fmt(s.delta)} (
              {fmt(s.percent)}%) · Excludes holdings and costs.
            </p>
            <p>
              Volume {fmt(s.volume)} · OI {fmt(s.oi?.interest)}{" "}
              {s.oi && "at " + marketTime(s.oi.start)} · OI change since
              preceding candle {fmt(s.oiChange)}
            </p>
          </>
        ) : (
          <p role="alert">Choose the earlier candle first.</p>
        )}
      </details>
      <details onToggle={(e) => openTable(e.currentTarget.open)}>
        <summary>Numerical observations · {rows.length}</summary>
        <div className="tools">
          <button
            disabled={offset + 50 >= rows.length}
            onClick={() => turn(offset / 50 + 1)}
          >
            Earlier rows
          </button>
          <button disabled={!offset} onClick={() => turn(offset / 50 - 1)}>
            Later rows
          </button>
        </div>
        {table && (
          <div style={{ overflowX: "auto" }}>
            <table>
              <caption>
                {unit} · Volume in traded units · OI in reported units
              </caption>
              <thead>
                <tr>
                  {[
                    "Inspect (IST)",
                    "Condition",
                    "Open",
                    "High",
                    "Low",
                    "Close",
                    "Volume",
                    "OI",
                    "Indicators",
                    "Origin",
                  ].map((n) => (
                    <th key={n}>{n}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {subset.map((x) => (
                  <tr key={x.start}>
                    <td>
                      <button onClick={() => choose(unix(x.start))}>
                        {marketTime(x.start)}
                      </button>
                    </td>
                    <td>
                      {x.breakBefore && "Gap before · "}
                      {x.state}
                    </td>
                    {[x.open, x.high, x.low, x.close, x.volume, x.interest].map(
                      (v, i) => (
                        <td key={i}>{fmt(v)}</td>
                      ),
                    )}
                    <td>{readings(x, style)}</td>
                    <td>
                      {x.kind} {x.acquisition?.join(", ")}{" "}
                      {x.revision != null && " revision " + x.revision}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </details>
    </>
  );
}
