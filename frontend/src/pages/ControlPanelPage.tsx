import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { apiRequest } from "@/api/apiClient";
import { AppLayout } from "@/app/AppLayout";
import { useMarket } from "@/components/useMarket";
import { marketTime } from "@/lib/display";
import "@/components/market.css";

type Master = {
  source: string;
  latest: { started: string; finished: string | null; issue: string | null } | null;
  successful: { id: number; digest: string; finished: string; modified: string | null; nse: number } | null;
  report: { date: string | null; path: string | null; issue: string | null; authorization?: string };
  update: { finished: string; issue: string | null; slot: string | null; catch_up: number } | null;
  applied: {
    finished: string; revision: number; nse_date: string;
    added: number; changed: number; unchanged: number; excluded: number;
    unresolved: Record<string, string>;
  } | null;
  revision: number;
  running: boolean;
  enabled: boolean;
  next_check: string | null;
  schedule_issue: string | null;
};

export function ControlPanelPage() {
  const [revision, refresh] = useState(0);
  const [busy, setBusy] = useState("");
  const active = useRef(false);
  const [error, setError] = useState("");
  const { data, status } = useMarket<Master>("/market/instrument-master", revision);
  const latest = data?.latest;
  const successful = data?.successful;
  const downloading = busy === "download" || (!!latest && !latest.finished);
  const older = successful && latest?.issue;
  const canApply = successful && !busy && !downloading && !data?.running && !data?.report.issue && !data?.report.authorization;
  const applied = data?.applied;
  const unresolved = Object.entries(applied?.unresolved ?? {});

  async function act(action: "download" | "update" | "schedule", query = "") {
    if (active.current || downloading) return;
    active.current = true;
    setBusy(action);
    setError("");
    try {
      await apiRequest(
        "/market/instrument-master/" + action + query,
        { method: "POST", signal: AbortSignal.timeout(60000) },
        "Check Instrument Master status before retrying.",
      );
    } catch (err) {
      setError((err as Error).message);
    } finally {
      active.current = false;
      setBusy("");
      refresh((value) => value + 1);
    }
  }

  return (
    <AppLayout>
      <main className="market space-y-4 p-4 sm:p-6">
        <h1>Control Panel</h1>
        <section>
          <h2>Instrument Master</h2>
          <p>Angel One SmartAPI · Current NSE equities</p>
          <div className="tools">
            <button type="button" className="primary" disabled={!data || !!busy || downloading} onClick={() => act("download")}>
              Download instrument master data
            </button>
            {older && successful ? (
              <button type="button" disabled={!canApply} onClick={() => act("update", "?snapshot=" + successful.digest)}>
                Verify and use earlier snapshot
              </button>
            ) : (
              <button type="button" disabled={!canApply} onClick={() => act("update")}>
                Update instruments list
              </button>
            )}
            {data && (
              <button type="button" disabled={!!busy || downloading} onClick={() => act("schedule", "?enabled=" + !data.enabled)}>
                {data.enabled ? "Suspend automatic updates" : "Enable automatic updates"}
              </button>
            )}
            <button type="button" onClick={() => refresh((value) => value + 1)}>
              Refresh status
            </button>
          </div>
          {status}
          {error && <p role="alert">{error}</p>}
          {downloading && <p role="status">Download in progress…</p>}
          {(busy === "update" || data?.running) && <p role="status">Verifying both instrument masters…</p>}
          {latest?.issue && <p role="alert">{latest.issue}</p>}
          {data?.update?.issue && <p role="alert">{data.update.issue}</p>}
          {!!data?.update?.catch_up && <p>Catch-up check for the {data.update.slot} NSE session.</p>}
          {data && (
            <dl>
              <div>
                <dt>Latest download attempt</dt>
                <dd>{latest ? marketTime(latest.started) : "No attempts yet"}</dd>
              </div>
              <div>
                <dt>Last successful download</dt>
                <dd>{successful ? marketTime(successful.finished) : "No snapshot downloaded"}</dd>
              </div>
              {successful?.modified && (
                <div>
                  <dt>Provider snapshot date</dt>
                  <dd>{marketTime(successful.modified)}</dd>
                </div>
              )}
              {successful && (
                <div>
                  <dt>NSE records in snapshot</dt>
                  <dd>{successful.nse.toLocaleString()}</dd>
                </div>
              )}
              <div>
                <dt>NSE verification</dt>
                <dd>{data.report.date ?? "Report date unavailable"}</dd>
                {data.report.path && <dd><code className="break-all">{data.report.path}</code></dd>}
                {data.report.issue && <dd>{data.report.issue}</dd>}
                {data.report.authorization && <dd>{data.report.authorization}</dd>}
              </div>
              <div>
                <dt>Automatic updates</dt>
                <dd>{data.enabled ? "Enabled" : "Off"}</dd>
                {data.enabled && <dd>{data.next_check ? marketTime(data.next_check) : data.schedule_issue}</dd>}
              </div>
              <div>
                <dt>Catalogue revision</dt>
                <dd>{data.revision || "No verified list yet"}</dd>
              </div>
              {applied && (
                <div>
                  <dt>Last successful update</dt>
                  <dd>{marketTime(applied.finished)} · NSE report {applied.nse_date}</dd>
                  <dd>{applied.added} added · {applied.changed} changed · {applied.unchanged} unchanged · {applied.excluded} excluded</dd>
                </div>
              )}
            </dl>
          )}
          {unresolved.length > 0 && (
            <details>
              <summary>{unresolved.length === 1 ? "1 record needs review" : unresolved.length + " records need review"}</summary>
              <ul>
                {unresolved.map(([symbol, reason]) => (
                  <li key={symbol}>{symbol} · {reason}</li>
                ))}
              </ul>
            </details>
          )}
          <Link to="/market">Browse instruments</Link>
        </section>
      </main>
    </AppLayout>
  );
}
