import { Facts } from "./MarketEvidence";
import { useState, type ReactNode } from "react";
import { useMarket } from "./useMarket";
import { marketTime } from "@/lib/display";
import "./market.css";

export type Listing = {
  id: string;
  name: string;
  symbol: string;
  exchange: string;
  kind: string;
  segment: string;
  start: string;
  end: string;
  known: string;
  status: string;
  underlying: string | null;
  strike: string | null;
  expiry: string | null;
  side: string | null;
  use: string;
  simulation: string;
};
export type Catalogue = {
  version: number;
  verified: string;
  checked: string;
  at: string;
  source: string;
  check?: { state: string; checked: string };
  items: Listing[];
};
function History({ item, book }: { item: Listing; book: Catalogue }) {
  const { data, status } = useMarket(
    "/market/details?" +
      new URLSearchParams({
        key: item.id,
        version: String(book.version),
        at: book.at,
      }),
  );
  return <div>{status ?? <Facts value={data} />}</div>;
}
export function Options({
  name,
  current,
  values,
  onChange,
}: {
  name: string;
  current: string;
  values: string[];
  onChange: (v: string) => void;
}) {
  return (
    <label>
      {name}
      <select
        aria-label={name}
        value={current}
        onChange={(e) => onChange(e.target.value)}
      >
        {values.map((v) => (
          <option key={v} value={v}>
            {v || "All"}
          </option>
        ))}
      </select>
    </label>
  );
}

export function MarketSearch({
  book,
  status,
  action,
}: {
  book?: Catalogue;
  status: ReactNode;
  action: (r: Listing) => ReactNode;
}) {
  const [q, type] = useState("");
  const [filters, filter] = useState<Record<string, string>>({});
  const [detail, inspect] = useState("");
  const [limit, more] = useState(30);
  const term = q.trim().toLowerCase();
  const exact = (r: Listing) =>
    [r.name, r.symbol].some((v) => v.toLowerCase() === term);
  const items = (book?.items ?? [])
    .filter(
      (r) =>
        [r.symbol, r.name, r.id].some((s) => s.toLowerCase().includes(term)) &&
        Object.entries(filters).every(
          ([k, v]) =>
            !v ||
            (k === "strike"
              ? Number(r.strike) === Number(v)
              : k === "underlying"
                ? (r.underlying || "").toLowerCase().includes(v.toLowerCase())
                : r[k as keyof Listing] === v),
        ),
    )
    .sort(
      (a, b) =>
        Number(exact(b)) - Number(exact(a)) ||
        a.symbol.localeCompare(b.symbol) ||
        b.start.localeCompare(a.start),
    );
  return (
    <div className="market">
      <label>
        Find an instrument
        <input
          type="search"
          placeholder="Name, symbol or Kanasu identity"
          value={q}
          onChange={(e) => {
            type(e.target.value);
            more(30);
          }}
        />
      </label>
      <details>
        <summary>Exchange and contract filters</summary>
        <div className="fields">
          {Object.entries({
            exchange: ["NSE", "BSE"],
            kind: ["Equity", "Index", "Future", "Option"],
            side: ["Call", "Put"],
          }).map(([k, v]) => (
            <Options
              key={k}
              name={k === "kind" ? "Instrument type" : k}
              current={filters[k] ?? ""}
              values={["", ...v]}
              onChange={(s) => filter({ ...filters, [k]: s })}
            />
          ))}
          {["underlying", "expiry", "strike"].map((k) => (
            <label key={k}>
              {k === "underlying" ? "Underlying identity" : k}
              <input
                type={
                  k === "expiry" ? "date" : k === "strike" ? "number" : "text"
                }
                value={filters[k] ?? ""}
                onChange={(e) => filter({ ...filters, [k]: e.target.value })}
              />
            </label>
          ))}
          <button type="button" onClick={() => filter({})}>
            Clear filters
          </button>
        </div>
      </details>
      {status}
      {book && (
        <>
          <p role="status">
            {marketTime(book.at)} ·{" "}
            {!book.version
              ? "Unknown · load a verified market reference to check this date."
              : items.length
                ? items.length + " matches"
                : "No matches. Try another date or filter."}
          </p>
          <ul className="suggestions">
            {items.slice(0, limit).map((r) => {
              const key = r.id + "|" + r.start;
              return (
                <li key={key}>
                  <strong>
                    {r.symbol} · {r.exchange} {r.segment}
                  </strong>{" "}
                  — {r.name}
                  <p>
                    {[r.kind, r.underlying, r.expiry, r.strike, r.side]
                      .filter(Boolean)
                      .join(" · ")}{" "}
                    · {r.id}
                  </p>
                  <p>
                    {r.status} · {r.use} · Simulation{" "}
                    {r.simulation === "Unsupported"
                      ? "unsupported"
                      : "checked at start"}
                  </p>
                  <p>
                    {marketTime(r.start)} – {marketTime(r.end)}
                  </p>
                  <div className="tools">
                    {action(r)}
                    <button
                      type="button"
                      aria-expanded={detail === key}
                      onClick={() => inspect(detail === key ? "" : key)}
                    >
                      History and details
                    </button>
                  </div>
                  {detail === key && <History item={r} book={book} />}
                </li>
              );
            })}
          </ul>
          {items.length > limit && (
            <button type="button" onClick={() => more(limit + 30)}>
              Show more
            </button>
          )}
        </>
      )}
    </div>
  );
}
