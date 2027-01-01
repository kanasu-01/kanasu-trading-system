import { useContext, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { SessionContext } from "@/auth/session";
import { apiRequest } from "@/api/apiClient";
import { useMarket } from "@/components/useMarket";
import { money } from "@/lib/display";
import { stocksLabel, type Setup } from "@/strategies/model";

type Choice = Setup & {
  setup: string;
  strategy: string;
  version: number;
  symbol: string;
  execution_symbol?: string | null;
  underlying_symbol?: string | null;
  values: Record<string, string>;
};
type Draft = { setup?: string; strategy?: string; version?: number; first?: string; last?: string };
const choiceKey = (value: Draft) => value.setup ? `${value.strategy}/${value.setup}/${value.version}` : "";

/** The last ten years up to yesterday, offered when no dates are saved. */
function tenYears() {
  const day = (value: Date) => value.toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  const last = new Date(Date.now() - 86_400_000);
  const first = new Date(last);
  first.setFullYear(first.getFullYear() - 10);
  return { first: day(first), last: day(last) };
}

type Props = {
  started: (activity: string, run?: string) => void;
  draftName?: "backtest-setup" | "walk-forward-setup";
  title?: string;
  endpoint?: string;
};

/** The four launch controls of M9.8.13 point 2.3 and M10 point 2.1. */
export function SetupForm({
  started,
  draftName = "backtest-setup",
  title = "Backtest",
  endpoint = "/backtesting/setups/start",
}: Props) {
  const session = useContext(SessionContext);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const request = useRef<{ fingerprint: string; id: string }>(null);
  const { data, status } = useMarket<Choice[]>("/backtesting/setups");
  const saved = session?.forms[draftName];
  const stored: Draft = JSON.parse(saved?.values.definition || "{}");
  // Only Backtest offers ten years; dates you chose are never changed.
  const draft: Draft = title === "Backtest" ? { ...tenYears(), ...stored } : stored;
  const choice = data?.find((value) => choiceKey(value) === choiceKey(draft));

  function edit(values: Draft) {
    session?.edit(draftName, { definition: JSON.stringify({ ...draft, ...values }) });
    fail("");
  }

  async function start(event: FormEvent) {
    event.preventDefault();
    if (!choice || !draft.first || !draft.last || busy) return;
    if (draft.first > draft.last) {
      fail("From date must be on or before To date.");
      return;
    }
    wait(true);
    fail("");
    const body = JSON.stringify({
      strategy: choice.strategy, setup: choice.setup, version: choice.version,
      first: draft.first, last: draft.last,
    });
    if (request.current?.fingerprint !== body) request.current = { fingerprint: body, id: crypto.randomUUID() };
    try {
      const result = await apiRequest<{ activity: string; run?: string }>(endpoint, {
        method: "POST", headers: { "Content-Type": "application/json", "X-Request-ID": request.current.id },
        body, signal: AbortSignal.timeout(180_000),
      }, `The ${title} could not start. Check the activity before retrying.`);
      request.current = null;
      started(result.activity, result.run);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <form onSubmit={start}>
        <fieldset disabled={busy}>
          <legend>Configuration</legend>
          <div className="gridfields">
            <label>Select strategy
              <select value={choiceKey(draft)} required onChange={(e) => {
                const value = data?.find((item) => choiceKey(item) === e.target.value);
                edit({ strategy: value?.strategy, setup: value?.setup, version: value?.version });
              }}>
                <option value="">Choose a named setup</option>
                {draft.setup && data && !choice && <option value={choiceKey(draft)} disabled>Saved setup unavailable</option>}
                {data?.map((value) => (
                  <option key={choiceKey(value)} value={choiceKey(value)}>
                    {value.name} · {value.exchange} · {stocksLabel(value)} · {value.interval} · r{value.revision} · setup v{value.version}
                  </option>
                ))}
              </select>
            </label>
            <label>From date <input type="date" required value={draft.first ?? ""}
              onChange={(e) => edit({ first: e.target.value })} /></label>
            <label>To date <input type="date" required value={draft.last ?? ""}
              onChange={(e) => edit({ last: e.target.value })} /></label>
          </div>
          {choice && (
            <dl>
              {(choice.stocks?.length ?? 0) > 1 ? (
                <div><dt>Stocks</dt><dd>
                  {stocksLabel(choice)}{choice.list_date && ` · list of ${choice.list_date}`}. Each stock is tested
                  separately with the full capital: {choice.stocks!.map((s) => s.symbol).join(", ")}
                </dd></div>
              ) : (
                <div><dt>Signal and execution</dt><dd>{choice.symbol} · {choice.execution_symbol ?? `Contract on ${choice.underlying_symbol}`}</dd></div>
              )}
              <div><dt>Signal and execution intervals</dt><dd>{choice.interval} · {choice.settings.resolution || choice.interval}</dd></div>
              <div><dt>Capital</dt><dd>{money(choice.capital)} · Results show Profit before fees</dd></div>
              <div><dt>Simulation assumptions</dt><dd>{choice.settings.confirmation} confirmation · Entry {choice.settings.entry.amount} {choice.settings.entry.unit} · Exit {choice.settings.exit.amount} {choice.settings.exit.unit} · {choice.settings.liquidate ? "Request final closure" : "Retain and value open positions"}</dd></div>
              {Object.keys(choice.values).length > 0 && (
                <div><dt>Parameters</dt><dd>{Object.entries(choice.values).map(([k, v]) => k + " " + v).join(" · ")}</dd></div>
              )}
            </dl>
          )}
          <button className="primary" type="submit" disabled={!choice || !draft.first || !draft.last}>
            Start {title}
          </button>
        </fieldset>
      </form>
      {saved?.dirty ? (
        <p>{session?.saving ? "Saving draft…" : "Unsaved changes"}</p>
      ) : saved?.saved && <p>Draft saved</p>}
      {status}
      {data?.length === 0 && <p>Create a named setup in <Link to="/strategies">Strategies</Link> first.</p>}
      {busy && <p role="status">Checking setup and historical data…</p>}
      {error && (
        <p role="alert">{error} <Link to="/market">Market Data</Link>{" · "}
          <Link to={choice ? "/strategies?setups=" + choice.strategy : "/strategies"}>Strategies</Link></p>
      )}
    </>
  );
}
