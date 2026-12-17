import { useState, lazy, Suspense } from "react";
import { useMarket, stamp } from "./useMarket";
import type { Book, Selection } from "@/pages/MarketPage";
const MarketSearch = lazy(() =>
  import("./MarketSearch").then((m) => ({ default: m.MarketSearch })),
);
import type { SymbolConfig } from "@/types/backtest";

export function InstrumentSelect({
  symbols,
  value,
  choose,
  disabled,
  historical = false,
  at,
  identity,
  pin,
  restore,
}: {
  symbols: SymbolConfig[];
  value: string;
  choose: (symbol: string) => void;
  disabled?: boolean;
  historical?: boolean;
  at?: string;
  identity?: string;
  pin?: (id: string) => void;
  restore?: (selection: Selection) => void;
}) {
  const [open, toggle] = useState(false);
  const { data, status } = useMarket<Book>(
    open
      ? "/market?" +
          new URLSearchParams({
            historical: String(historical),
            ...(at ? { at: stamp(at)! } : {}),
          })
      : "",
  );
  const [text, search] = useState("");
  const matches = new Set(
    symbols.filter((item) =>
      (item.exchange + " " + item.symbol)
        .toLowerCase()
        .includes(text.toLowerCase().trim()),
    ),
  );
  const counts = new Map<string, number>();
  for (const item of symbols)
    counts.set(item.symbol, (counts.get(item.symbol) ?? 0) + 1);
  const current = symbols.find((s) => s.symbol === value);
  return (
    <div className="space-y-2 text-sm">
      <input
        className="w-full"
        type="search"
        aria-label="Filter instruments"
        placeholder="Symbol or exchange"
        disabled={disabled}
        value={text}
        onChange={(e) => search(e.target.value)}
      />
      <select
        aria-label="Symbol"
        className="w-full rounded border border-slate-700 bg-slate-900 p-2"
        required
        disabled={disabled}
        value={value}
        onChange={(e) => choose(e.target.value)}
      >
        <option value="">Choose instrument</option>
        {symbols
          .filter((s) => matches.has(s) || s === current)
          .map((s) => (
            <option
              disabled={counts.get(s.symbol)! > 1}
              key={s.exchange + "-" + s.symbol}
              value={s.symbol}
            >
              {s.exchange} · {s.symbol}
            </option>
          ))}
      </select>
      {pin && (
        <>
          <p>
            {identity
              ? "Pinned listing · " + identity
              : "Symbol only · a unique dated match is required."}
          </p>
          <button
            type="button"
            className="underline"
            disabled={disabled}
            aria-expanded={open}
            onClick={() => toggle(!open)}
          >
            Browse market listings
          </button>
          {open && (
            <Suspense fallback={<p>Loading instruments…</p>}>
              {data?.records
                .filter(
                  (record, i, all) =>
                    !record.request.deleted &&
                    i ===
                      all.findIndex(
                        (x) => x.request.key === record.request.key,
                      ),
                )
                .map((record) => {
                  const choice = record.request.selection;
                  if (
                    !choice ||
                    choice.signal !== choice.execution ||
                    choice.activity !==
                      (historical ? "Backtesting" : "Paper Trading") ||
                    !data.items.some(
                      (item) =>
                        item.id === choice.execution &&
                        item.simulation !== "Unsupported" &&
                        item.symbol === value,
                    )
                  )
                    return null;
                  const compatible =
                    restore &&
                    choice.through &&
                    !choice.group &&
                    !choice.index &&
                    !choice.relative &&
                    !choice.weekday &&
                    !choice.warmup &&
                    choice.strategy === choice.resolution &&
                    ["5m", "15m"].includes(choice.strategy);
                  return (
                    <button
                      key={record.request.key}
                      type="button"
                      disabled={disabled}
                      className="block underline"
                      onClick={() => {
                        if (compatible) {
                          if (
                            !confirm(
                              "Replace the listing, interval and dates with these saved inputs?",
                            )
                          )
                            return;
                          restore(choice);
                        } else pin(choice.signal);
                        toggle(false);
                      }}
                    >
                      {compatible
                        ? "Load dates and listing"
                        : "Use listing only"}{" "}
                      · {record.request.name} · Revision {record.revision}
                    </button>
                  );
                })}
              <MarketSearch
                book={data}
                status={status}
                action={(r) => (
                  <button
                    type="button"
                    disabled={
                      disabled ||
                      r.simulation === "Unsupported" ||
                      !symbols.some(
                        (s) =>
                          s.symbol === r.symbol && s.exchange === r.exchange,
                      )
                    }
                    onClick={() => {
                      pin(r.id);
                      toggle(false);
                    }}
                  >
                    Choose listing
                  </button>
                )}
              />
            </Suspense>
          )}
        </>
      )}
      {current && counts.get(current.symbol)! > 1 && (
        <p role="alert">
          This symbol is listed on multiple exchanges. Choose a uniquely
          identified instrument.
        </p>
      )}
      {!matches.size && (
        <p role="status">
          {symbols.length
            ? "No matches. Clear the filter to see all choices."
            : "No instruments available."}
        </p>
      )}
      <p className="text-slate-400">
        {historical
          ? "Historical selection only · coverage checked per request."
          : "Paper Trading eligibility is checked at start."}
      </p>
    </div>
  );
}
