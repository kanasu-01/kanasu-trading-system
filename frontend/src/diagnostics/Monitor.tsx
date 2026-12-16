import {
  Component,
  useEffect,
  useState,
  useCallback,
  useRef,
  type ReactNode,
} from "react";
import { Link, useLocation } from "react-router-dom";
import { apiRequest } from "@/api/apiClient";
import { AppLayout } from "@/app/AppLayout";
import {
  System,
  logs,
  system,
  date,
  type Status,
  type Condition,
} from "./system";

export function Monitor({
  children,
  enabled,
}: {
  children: ReactNode;
  enabled: boolean;
}) {
  return enabled ? <PrivateMonitor>{children}</PrivateMonitor> : children;
}
function PrivateMonitor({ children }: { children: ReactNode }) {
  const [offline, setOffline] = useState(!navigator.onLine);
  const [status, update] = useState<Status>();
  const [stale, mark] = useState(!navigator.onLine);
  const [busy, pending] = useState(false);
  const [problem, report] = useState("");
  const [revision, retry] = useState(0);
  const refresh = useCallback(() => retry((n) => n + 1), []);
  const { pathname } = useLocation();
  const lost = useRef(false);
  useEffect(() => {
    const online = () => {
      setOffline(false);
      refresh();
    };
    const disconnected = () => {
      setOffline(true);
      mark(true);
      lost.current = true;
    };
    const visible = () => {
      if (!document.hidden) refresh();
    };
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("online", online);
    window.addEventListener("offline", disconnected);
    return () => {
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("online", online);
      window.removeEventListener("offline", disconnected);
    };
  }, [refresh]);
  useEffect(() => {
    function error(e: Event) {
      report((e as CustomEvent<string>).detail);
    }
    window.addEventListener("kanasu:diagnostic", error);
    return () => window.removeEventListener("kanasu:diagnostic", error);
  }, []);
  useEffect(() => {
    if (offline) return;
    let current = true;
    async function check() {
      pending(true);
      try {
        const result = await apiRequest<Status>(
          "/system/status",
          { signal: AbortSignal.timeout(8000) },
          "Unable to verify service status.",
        );
        if (!current) return;
        if (!Array.isArray(result.services) || !result.checked) throw Error();
        update(result);
        mark(false);
        if (lost.current) {
          lost.current = false;
          void apiRequest<{ request: string }>(
            "/system/browser/connection_lost",
            { method: "POST" },
            "Unable to record outage.",
          ).then(
            (r) => {
              if (current) report(r.request);
            },
            () => {
              lost.current = true;
            },
          );
        }
      } catch {
        if (current) {
          mark(true);
          lost.current = true;
        }
      } finally {
        if (current) {
          pending(false);
          timer = window.setTimeout(check, 15000);
        }
      }
    }
    let timer = window.setTimeout(check, revision ? 0 : 300);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [offline, revision]);
  const logging = status?.services.find((s) => s.name === "Technical logs");
  const state: Condition = offline
    ? "Unavailable"
    : stale
      ? busy
        ? "Recovering"
        : "Unavailable"
      : !status
        ? "Unknown"
        : status.services.some((s) =>
              ["Unavailable", "Degraded"].includes(s.state),
            )
          ? "Degraded"
          : status.services.some((s) => s.state === "Recovering")
            ? "Recovering"
            : status.services.some((s) => s.state === "Unknown")
              ? "Unknown"
              : "Operational";
  return (
    <System.Provider value={{ status, state, offline, stale, busy, refresh }}>
      {stale && (
        <div className="notice" role="alert">
          {offline ? "Browser offline." : "Kanasu server unreachable."}{" "}
          Information may be outdated. Last contact {date(status?.checked)}.
          <button disabled={busy || offline} onClick={refresh}>
            Retry connection
          </button>
        </div>
      )}
      {!stale &&
        logging &&
        ["Degraded", "Unavailable"].includes(logging.state) &&
        pathname !== logs &&
        pathname !== system && (
          <div className="notice" role="alert">
            Technical logs · {logging.detail}
            <Link className="diagnostic-link" to={logs}>
              Check log storage
            </Link>
          </div>
        )}
      {problem && pathname !== logs && (
        <div className="notice">
          A problem was detected.{" "}
          <Link className="diagnostic-link" to={logs + "?request=" + problem}>
            View related diagnostics
          </Link>
          <button onClick={() => report("")}>Dismiss</button>
        </div>
      )}
      <WorkspaceBoundary key={pathname}>{children}</WorkspaceBoundary>
    </System.Provider>
  );
}

class WorkspaceBoundary extends Component<{ children: ReactNode }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch() {
    void apiRequest<{ request: string }>(
      "/system/browser/browser_error",
      { method: "POST" },
      "Unable to record display failure.",
    ).then(
      (r) =>
        window.dispatchEvent(
          new CustomEvent("kanasu:diagnostic", { detail: r.request }),
        ),
      () => {},
    );
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <AppLayout>
        <div className="notice" role="alert">
          This workspace could not be displayed. Check activity status before
          submitting again.
          <Link to={system}>Service status</Link>
          <button onClick={() => this.setState({ failed: false })}>
            Reload workspace
          </button>
        </div>
      </AppLayout>
    );
  }
}
