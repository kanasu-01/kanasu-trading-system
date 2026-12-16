import { marketTime } from "@/lib/display";
import { useEffect, useState } from "react";
import { listSavedBacktests } from "@/api/backtestApi";
import type { SavedBacktestOption } from "@/types/backtest";

type Props = { onOpen: (id: string) => void; disabled?: boolean };

export function SavedBacktests({ onOpen, disabled }: Props) {
  const [query, search] = useState("");
  const [revision, retry] = useState(0);
  const [options, setOptions] = useState<SavedBacktestOption[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    listSavedBacktests().then(
      (items) => {
        if (active) setOptions(items);
      },
      (error) => {
        if (active) setError(error.message);
      },
    );
    return () => {
      active = false;
    };
  }, [revision]);

  if (error)
    return (
      <p role="alert">
        {error}{" "}
        <button
          onClick={() => {
            setError("");
            retry((r) => r + 1);
          }}
        >
          Retry saved results
        </button>
      </p>
    );
  if (!options) return <p>Loading saved Backtests…</p>;
  if (!options.length) return <p>No saved Backtests found.</p>;
  const matches = options.filter((item) =>
    [
      item.evidence_id,
      item.symbol,
      item.timeframe,
      item.created_at,
      marketTime(item.created_at),
      item.status,
    ]
      .join(" ")
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  );
  return (
    <div className="space-y-2">
      <input
        aria-label="Find saved Backtests"
        type="search"
        placeholder="Symbol, date or evidence ID"
        value={query}
        onChange={(e) => search(e.target.value)}
      />
      {!matches.length && (
        <p role="status">No matches. Clear the search to see all results.</p>
      )}
      <label className="block space-y-2 text-sm">
        <span>Saved Backtests</span>
        <select
          className="block w-full rounded border border-slate-700 bg-slate-900 p-2"
          disabled={disabled}
          value=""
          onChange={(event) => onOpen(event.target.value)}
        >
          <option value="" disabled>
            Choose a saved result
          </option>
          {matches.map((item) => (
            <option key={item.evidence_id} value={item.evidence_id}>
              {item.symbol} {item.timeframe} · {marketTime(item.created_at)} ·{" "}
              {item.status} · {item.evidence_id}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
