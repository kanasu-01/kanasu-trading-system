import { useState, useEffect } from "react";
import { send, type Projection } from "./model";
import { ApiRequestError } from "@/api/apiClient";

export function useProjection(query: object | null, live?: string) {
  const [result, set] = useState<{
    key: string;
    data?: Projection;
    error?: string;
  }>();
  const key = JSON.stringify(query);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (key === "null") return;
    let active = true,
      timer: number | undefined;
    const controller = new AbortController();
    async function update() {
      try {
        const data = await send<Projection>(
          "/market/charts",
          JSON.parse(key),
          AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]),
        );
        if (active) set({ key, data });
      } catch (e) {
        const retain =
          e instanceof ApiRequestError && (e.status === 0 || e.status >= 500);
        if (active)
          set((old) => ({
            key,
            error: e instanceof Error ? e.message : "Chart unavailable",
            data: retain && old?.key === key ? old.data : undefined,
          }));
      }
      if (active && live) timer = window.setTimeout(update, 4000);
    }
    void update();
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
    };
  }, [key, live, attempt]);
  useEffect(
    () => () => {
      if (live)
        void send("/market/live", { view: live, instruments: [] }).catch(
          () => {},
        );
    },
    [live],
  );
  return {
    ...(key === result?.key ? result : {}),
    retry: () => retry((n) => n + 1),
  };
}
