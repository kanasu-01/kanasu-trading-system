import { useContext, useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { AppLayout } from "@/app/AppLayout";
import { apiRequest } from "@/api/apiClient";
import { System, logs, system, date } from "./system";
import { Logs } from "./Logs";
import "./system.css";

function Services() {
  const { status, stale, offline, refresh, busy } = useContext(System);
  const [connecting, wait] = useState(false);
  const [error, report] = useState("");
  async function connect() {
    wait(true);
    report("");
    try {
      const result = await apiRequest<{ authentication: string }>(
        "/provider/connect",
        { method: "POST" },
        "Authentication could not be verified.",
      );
      if (result.authentication !== "Authenticated")
        report("Authentication unverified. Check broker settings.");
    } catch (e) {
      report((e as Error).message);
    } finally {
      wait(false);
      refresh();
    }
  }
  return (
    <>
      <div className="actions">
        <button onClick={refresh} disabled={offline || busy}>
          {busy ? "Checking…" : "Check services again"}
        </button>
        Last successful contact · {date(status?.checked)}
      </div>
      <p>
        Internet ·{" "}
        {offline
          ? "Browser offline"
          : "Browser online, internet access unverified"}
        . Checks never start or resume a simulation.
      </p>
      {error && <p role="alert">{error}</p>}
      <section aria-label="Service status">
        {status?.services.map((s) => (
          <article key={s.name} className="service">
            <div>
              <h2>{s.name}</h2>
              <p>
                {stale ? "Outdated · " : ""}
                {s.detail}
              </p>
              {s.last != null && (
                <small>
                  Last successful{" "}
                  {s.name === "Live Market Data"
                    ? "update"
                    : s.name === "Historical Data"
                      ? "retrieval"
                      : s.name === "Backup"
                        ? "backup"
                        : "contact"}{" "}
                  · {date(s.last)}
                </small>
              )}
            </div>
            <div>
              <span
                className="condition"
                data-state={stale ? "Unknown" : s.state}
              >
                {stale ? "Unknown" : s.state}
              </span>
              {s.name === "Angel One API" && (
                <div className="actions">
                  {s.state === "Unavailable" && !stale && (
                    <button disabled={connecting} onClick={connect}>
                      {connecting ? "Authenticating…" : "Reconnect"}
                    </button>
                  )}
                  <Link to="/account">Account</Link>
                </div>
              )}
            </div>
          </article>
        ))}
      </section>
    </>
  );
}
export function SystemPage({ showLogs = false }: { showLogs?: boolean }) {
  return (
    <AppLayout>
      <main className="account system">
        <div className="eyebrow">Settings</div>
        <h1>System &amp; Services</h1>
        <nav className="tabs" aria-label="System & Services">
          <NavLink end to={system}>
            Service status
          </NavLink>
          <NavLink to={logs}>Logs &amp; Diagnostics</NavLink>
        </nav>
        {showLogs ? <Logs /> : <Services />}
      </main>
    </AppLayout>
  );
}
