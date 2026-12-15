import { useEffect, useState } from "react";
import { getSavedBacktest } from "@/api/backtestApi";
import type { BacktestRunResponse } from "@/types/backtest";

// The page keys this controller by immutable evidence ID. Never carry a
// cursor, loaded result or pending timer from one selection to the next.
export function useReplayController(evidenceId: string) {
  const [result, setResult] = useState<BacktestRunResponse>();
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getSavedBacktest(evidenceId).then(
      (data) => {
        if (active) setResult(data);
      },
      (error) => {
        if (active) setError(error.message);
      },
    );
    return () => {
      active = false;
    };
  }, [evidenceId]);

  const bars = result?.bar_records ?? [];
  const last = bars.length - 1;
  const isPlaying = playing && cursor < last;
  useEffect(() => {
    if (!isPlaying) return;
    const timer = window.setTimeout(() => setCursor(cursor + 1), 600 / speed);
    return () => window.clearTimeout(timer);
  }, [isPlaying, cursor, speed]);

  function seek(index: number) {
    setPlaying(false);
    setCursor(Math.max(0, Math.min(index, last)));
  }

  return {
    // All downstream panels, overlays and tooltips receive only this prefix.
    records: bars.slice(0, cursor + 1),
    runId: result?.run_id,
    attempt: result?.attempt_id,
    symbol: result?.symbol,
    timeframe: result?.timeframe,
    timezone: result?.timezone,
    status: result?.evidence_status,
    capital: result?.initial_capital,
    cursor,
    isPlaying,
    speed,
    setSpeed,
    error,
    atEnd: cursor >= last,
    nextBar: () => seek(cursor + 1),
    prevBar: () => seek(cursor - 1),
    play: () => setPlaying(true),
    pause: () => setPlaying(false),
    reset: () => seek(0),
    runFullReplay: () => seek(last),
  };
}
