import { useContext, useState } from "react";
import { Link } from "react-router-dom";
import { System, system, logs, date } from "@/diagnostics/system";

export function StatusBar() {
  const { status, offline, stale, busy } = useContext(System);
  const [expanded, toggle] = useState(false);
  const service = (name: string) =>
    status?.services.find((s) => s.name === name);
  const market = service("Live Market Data");
  const verified = !!status && !stale && !offline;
  function activity(name: string) {
    const item = service(name);
    if (!verified || !item || item.state === "Unavailable") return "Unknown";
    if (name === "Paper Trading")
      return item.detail.startsWith("Session active") ? "Active" : item.state;
    return item.detail.split(" · ").slice(0, 2).join(" · ");
  }
  return (
    <footer className="status-bar">
      <div className="status-summary">
        <span>
          Server{" "}
          <strong>
            {offline
              ? "Unknown"
              : stale
                ? busy
                  ? "Reconnecting"
                  : "Unreachable"
                : verified
                  ? "Connected"
                  : busy
                    ? "Checking…"
                    : "Unknown"}
          </strong>
        </span>
        <span>
          Market{" "}
          <strong>
            {verified
              ? (market?.detail.replace("outdated update", "stale data") ??
                "Unknown")
              : "Unknown"}
          </strong>
          {verified && market?.last != null && " · " + date(market.last)}
        </span>
        <span>Backtesting · {activity("Backtesting")}</span>
        <span>WFA · {activity("Walk-Forward Analysis")}</span>
        <span>Paper Trading · {activity("Paper Trading")}</span>
        <button
          aria-expanded={expanded}
          aria-controls="status-details"
          onClick={() => toggle(!expanded)}
        >
          {expanded ? "Less" : "Status details"} {expanded ? "▴" : "▾"}
        </button>
      </div>
      <div id="status-details" hidden={!expanded}>
        <p>
          Network ·{" "}
          {offline
            ? "Browser offline"
            : "Browser online · internet access unverified"}
        </p>
        <p>
          Broker authentication ·{" "}
          {verified
            ? (service("Angel One API")?.detail ?? "Unknown")
            : "Unknown"}
        </p>
        <p>Last confirmed · {date(status?.checked)}</p>
        {!verified && (
          <p>
            Market, Backtesting, WFA and Paper Trading · Unknown. Last recorded
            details follow.
          </p>
        )}
        {status &&
          [
            "Live Market Data",
            "Backtesting",
            "Walk-Forward Analysis",
            "Paper Trading",
          ].map((name) => (
            <p key={name}>
              {name} · {service(name)?.detail ?? "Unknown"}
            </p>
          ))}
        <p>Last market receipt · {date(market?.last)}</p>
        <Link className="diagnostic-link" to={system}>
          System &amp; Services
        </Link>{" "}
        ·{" "}
        <Link className="diagnostic-link" to={logs}>
          Logs &amp; Diagnostics
        </Link>
      </div>
    </footer>
  );
}
