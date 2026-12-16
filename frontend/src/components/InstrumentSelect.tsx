import { useState } from "react";
import type { SymbolConfig } from "@/types/backtest";

export function InstrumentSelect({
  symbols,
  value,
  choose,
  disabled,
  historical = false,
}: {
  symbols: SymbolConfig[];
  value: string;
  choose: (symbol: string) => void;
  disabled?: boolean;
  historical?: boolean;
}) {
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
