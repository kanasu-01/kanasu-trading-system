import { useEffect, useState } from "react";
import { apiRequest } from "@/api/apiClient";
export const stamp = (date: string) => (date ? date + "+05:30" : undefined);
export const local = (date: string | undefined) =>
  date
    ? new Date(Date.parse(date) + 330 * 60000).toISOString().slice(0, 16)
    : "";

export function useMarket<T>(path: string, revision = 0) {
  const [state, set] = useState<{ key: string; value?: T; error?: string }>();
  const [tries, retry] = useState(0);
  const key = JSON.stringify([path, tries, revision]);
  useEffect(() => {
    if (!path) return;
    let active = true;
    const controller = new AbortController();
    const slow = setTimeout(() => controller.abort(), 15000);
    apiRequest<T>(
      path,
      { signal: controller.signal },
      "Check market records and retry.",
    ).then(
      (value) => {
        if (active) set({ key, value });
      },
      (e) => {
        if (active) set({ key, error: e.message });
      },
    );
    return () => {
      active = false;
      clearTimeout(slow);
      controller.abort();
    };
  }, [path, key]);
  const current = state?.key === key ? state : undefined;
  return {
    data: current?.value,
    status: !path ? null : current?.error ? (
      <p role="alert">
        {current.error}{" "}
        <button type="button" onClick={() => retry((n) => n + 1)}>
          Retry
        </button>
      </p>
    ) : !current ? (
      <p role="status">Searching market records…</p>
    ) : null,
  };
}
