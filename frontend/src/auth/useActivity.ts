import { useContext, useEffect, useState } from "react";
import { apiRequest } from "@/api/apiClient";
import { SessionContext } from "./session";

type Activity = { running: number; state: string; evidence?: string };

// The request identity has no authority. Only a fresh authenticated read can
// resolve the outcome of a response lost during logout or disconnection.
let pending: string | undefined;
export function beginAttempt() {
  if (pending)
    throw new Error("Verify the last Backtest before submitting again.");
  pending = crypto.randomUUID();
  return pending;
}
export function resolveAttempt() {
  pending = undefined;
}

export function useActivity() {
  const protectedPage = !!useContext(SessionContext);
  const [status, setStatus] = useState(
    protectedPage ? "Checking current Backtests…" : "",
  );
  const [revision, update] = useState(0);
  const [result, report] = useState("");
  useEffect(() => {
    if (!protectedPage) return;
    let live = true;
    let timer: number;
    async function check() {
      const identity = pending;
      try {
        const response = await apiRequest<Activity>(
          "/backtest/activity" + (identity ? "?request_id=" + identity : ""),
          undefined,
          "Status unavailable.",
        );
        if (!live) return;
        if (identity !== pending) {
          timer = window.setTimeout(check, 250);
          return;
        }
        if (identity && ["QUEUED", "PREPARING", "RUNNING", "FINALIZING", "STOPPING"].includes(response.state)) {
          setStatus(
            "Backtest in progress. Results will appear in saved Backtests.",
          );
          timer = window.setTimeout(check, 2000);
        } else {
          if (identity)
            report(
              response.evidence
                ? "Previous request finished. Review saved Backtests before starting a new test."
                : "No running attempt found. Review saved results before submitting again.",
            );
          resolveAttempt();
          setStatus("");
        }
      } catch {
        if (live)
          setStatus(
            "Could not verify the previous request. Check status before submitting again.",
          );
      }
    }
    void check();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [protectedPage, revision]);

  function verify() {
    setStatus("Checking current Backtests…");
    update((value) => value + 1);
  }
  return { status, verify, result };
}
