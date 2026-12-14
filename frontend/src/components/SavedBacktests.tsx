import { useEffect, useState } from "react";
import { listSavedBacktests } from "@/api/backtestApi";
import type { SavedBacktestOption } from "@/types/backtest";

type Props = { onOpen: (id: string) => void; disabled?: boolean };

export function SavedBacktests({ onOpen, disabled }: Props) {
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
  }, []);

  if (error) return <p role="alert">{error}</p>;
  if (!options) return <p>Loading saved Backtests…</p>;
  if (!options.length) return <p>No saved Backtests found.</p>;
  return (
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
        {options.map((item) => (
          <option key={item.evidence_id} value={item.evidence_id}>
            {item.symbol} {item.timeframe} · {item.created_at} · {item.status} ·{" "}
            {item.evidence_id}
          </option>
        ))}
      </select>
    </label>
  );
}
