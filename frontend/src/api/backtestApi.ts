import { beginAttempt, resolveAttempt } from "@/auth/useActivity";
import { apiRequest } from "@/api/apiClient";

import type {
  BacktestConfigResponse,
  BacktestRunRequest,
  BacktestRunResponse,
  SavedBacktestOption,
} from "@/types/backtest";

export async function getBacktestConfig():
Promise<BacktestConfigResponse> {
  return apiRequest<BacktestConfigResponse>(
    "/backtest/config",
    undefined,
    "Failed to fetch backtest config",
  );
}

export async function runBacktest(
  payload: BacktestRunRequest,
): Promise<BacktestRunResponse | { id: string; activity: string }> {
  const id = beginAttempt();
  const response = await apiRequest<{ id: string; activity: string }>(
    "/activities/backtest",
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Request-ID": id,
      },
      body: JSON.stringify(payload),
    },
    "Backtest execution failed",
  );
  resolveAttempt();
  return response;
}

export function listSavedBacktests() {
  return apiRequest<SavedBacktestOption[]>(
    "/backtest/results", undefined, "Saved Backtests are unavailable.",
  );
}

export async function getSavedBacktest(evidenceId: string) {
  const result = await apiRequest<BacktestRunResponse>(
    `/backtest/results/${encodeURIComponent(evidenceId)}`, undefined,
    "Saved Backtest is unavailable.",
  );
  if (result.evidence_id !== evidenceId || result.status !== "completed" ||
      !Array.isArray(result.bar_records) ||
      result.bar_records.some(bar => !bar.financials || !Array.isArray(bar.executions))) {
    throw new Error("Verified executions and financial records are unavailable.");
  }
  return result;
}
