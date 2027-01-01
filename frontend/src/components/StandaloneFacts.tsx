import { gain, money, marketTime } from "@/lib/display";
import type { StandaloneFacts as Facts } from "@/types/backtest";

const at = (p: { start: string; end: string }) =>
  marketTime(p.start) + " to " + marketTime(p.end);

/** What a standalone run observed and assumed, restored with the saved result. */
export function StandaloneFacts({ facts }: { facts: Facts }) {
  const { requested, observed, warmup, gaps, no_trades, excluded_sessions } =
    facts.coverage;
  const { special_sessions, uncovered_years } = facts.coverage;
  const position = facts.open_position;
  return (
    <section className="space-y-2 text-sm" aria-label="Coverage and assumptions">
      <p>
        <strong>Profit before fees.</strong> Fees and taxes are not deducted.
      </p>
      {!!gaps?.length && (
        <div role="alert">
          <strong>Incomplete candle coverage</strong>
          <ul>
            {gaps.map((gap) => (
              <li key={gap.period + gap.start}>
                {gap.period} · {gap.interval} · {at(gap)} · {gap.reason}
              </li>
            ))}
          </ul>
        </div>
      )}
      {requested && (
        <p>
          Requested {requested.from} to {requested.to}
          {observed && " · Candles observed " + at(observed)}
          {warmup && " · Warm-up " + at(warmup)}
        </p>
      )}
      {!!excluded_sessions?.length && (
        <p>
          Closed sessions skipped:{" "}
          {excluded_sessions.map((s) => s.date).join(", ")}
        </p>
      )}
      {!!special_sessions?.length && (
        <p>Special sessions included: {special_sessions.map(at).join(", ")}</p>
      )}
      {!!uncovered_years?.length && (
        <p>
          No exchange holiday list is held for {uncovered_years.join(", ")}, so
          a holiday there counts as missing data.
        </p>
      )}
      {!!no_trades?.length && (
        <p>Verified no-trade periods: {no_trades.map(at).join(", ")}</p>
      )}
      {!!facts.coverage.assumed_sessions && (
        <p>
          Regular session hours assumed for {facts.coverage.assumed_sessions}{" "}
          sessions.
        </p>
      )}
      {facts.assumptions.length > 0 && (
        <>
          <strong>Assumptions used</strong>
          <ul>
            {facts.assumptions.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </>
      )}
      {position && (
        <p>
          Open position, valued separately: {position.quantity} bought at{" "}
          {money(position.entry_price)} · Last price{" "}
          {money(position.last_price)} at {marketTime(position.priced_at)} ·
          Unrealized profit before fees {gain(position.unrealized_pnl)}
        </p>
      )}
    </section>
  );
}
