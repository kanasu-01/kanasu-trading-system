import { Evidence } from "@/components/MarketEvidence";
import { marketTime, money } from "@/lib/display";
import { useState } from "react";
import { logs } from "@/diagnostics/system";
import { Link, useSearchParams } from "react-router-dom";
import { CandleChart } from "../components/CandleChart";
import { DecisionBox } from "../components/DecisionBox";
import { SavedBacktests } from "../components/SavedBacktests";
import { PerformancePanel } from "../PerformancePanel";
import { Button } from "@/components/ui/button";
import { AppLayout } from "../app/AppLayout";
import { Orders } from "@/components/Orders";
import { fromBars } from "@/components/orderSettings";
import { useReplayController } from "../runtime/replay/useReplayController";

export function ReplayPage() {
  const [params, setParams] = useSearchParams();
  const [revision, retry] = useState(0);
  const evidence = params.get("evidence");
  return (
    <AppLayout>
      <main className="space-y-5 p-4">
        <h1 className="text-xl font-semibold">Historical Replay</h1>
        <SavedBacktests onOpen={(id) => setParams({ evidence: id })} />
        {evidence && <Evidence id={evidence} />}
        {evidence === "" && (
          <p role="alert">Invalid evidence address. Choose a saved result.</p>
        )}
        {evidence && (
          <Playback
            key={evidence + ":" + revision}
            evidence={evidence}
            retry={() => retry((n) => n + 1)}
          />
        )}
      </main>
    </AppLayout>
  );
}

function Playback({
  evidence,
  retry,
}: {
  evidence: string;
  retry: () => void;
}) {
  const {
    records,
    cursor,
    isPlaying,
    error,
    runId,
    attempt,
    symbol,
    timeframe,
    timezone,
    status,
    speed,
    setSpeed,
    atEnd,
    nextBar,
    prevBar,
    play,
    pause,
    reset,
    runFullReplay,
    capital,
  } = useReplayController(evidence);
  const bar = records[cursor];

  if (error)
    return (
      <div>
        <p role="alert">{error}</p>
        <button onClick={retry}>Retry Replay</button>
      </div>
    );
  if (!runId) return <p>Loading replay data…</p>;
  if (!bar)
    return (
      <p>
        Run {runId} · Initial capital {money(capital)} · No recorded candles to
        replay.
      </p>
    );
  return (
    <>
      {status && status !== "ACCEPTED" && (
        <p role="alert">
          Incomplete historical evidence. Check the recorded status before
          relying on these candles.
        </p>
      )}
      <div className="break-all text-sm text-slate-400">
        {attempt && (
          <Link
            className="diagnostic-link"
            to={logs + "?activity=" + encodeURIComponent(attempt)}
          >
            Activity diagnostics
          </Link>
        )}
        {symbol} · {timeframe} · {bar.strategy} · Run {runId} · Evidence{" "}
        {status} · {evidence}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          onClick={prevBar}
          disabled={!cursor}
          aria-label="Previous candle"
        >
          ◀
        </Button>
        <Button
          variant="outline"
          size="sm"
          onClick={nextBar}
          disabled={atEnd}
          aria-label="Next candle"
        >
          ▶
        </Button>
        <Button size="sm" onClick={play} disabled={isPlaying || atEnd}>
          Play
        </Button>
        <Button
          variant="secondary"
          size="sm"
          onClick={pause}
          disabled={!isPlaying}
        >
          Pause
        </Button>
        <Button variant="outline" size="sm" onClick={reset}>
          Reset
        </Button>
        <Button size="sm" onClick={runFullReplay}>
          Run Full
        </Button>
        <select
          className="rounded bg-slate-800 p-1"
          aria-label="Playback speed"
          value={speed}
          onChange={(event) => setSpeed(Number(event.target.value))}
        >
          {[0.5, 1, 2, 4].map((rate) => (
            <option value={rate} key={rate}>
              {rate}×
            </option>
          ))}
        </select>
        <span className="text-sm">
          Candle {cursor + 1} · {marketTime(bar.timestamp)}
        </span>
      </div>
      <div>
        <CandleChart
          result={evidence}
          symbol={symbol}
          timeframe={timeframe}
          records={records}
          cursor={cursor}
          timezone={timezone}
        />
      </div>
      <div className="flex flex-wrap gap-2">
        <DecisionBox label="Strategy signal" value={bar.signal} />
        <DecisionBox label="Strategy state" value={bar.state} />
        {Object.entries(bar.decision_snapshot)
          .filter(([key]) => key !== "orders")
          .map(([key, value]) => (
            <DecisionBox key={key} label={key} value={value} />
          ))}
      </div>
      <Orders
        events={fromBars(records)}
        activity={`Replay · ${attempt} · ${evidence}`}
      />
      <PerformancePanel
        dataset={"Historical Replay · " + evidence}
        records={records}
        cursor={cursor}
      />
    </>
  );
}
