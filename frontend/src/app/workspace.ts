import { apiRequest } from "@/api/apiClient";
import type { FormName, Inputs } from "@/auth/session";

export type Snapshot<T> = {
  version: number;
  base: number;
  saved: number | null;
  values: T;
};
export function read<T>(name: string) {
  return apiRequest<Snapshot<T>>(
    "/workspace/" + name,
    undefined,
    "Cannot load saved work. Retry before making changes.",
  );
}
export function write<T>(
  name: string,
  version: number,
  values: T,
  base = 0,
  request = crypto.randomUUID(),
) {
  return apiRequest<Snapshot<T>>(
    "/workspace/" + name,
    {
      method: "PUT",
      signal: AbortSignal.timeout(15000),
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ version, base, request, values }),
    },
    "Save failed. Your inputs are still here.",
  );
}
export function savedAt(time: number) {
  return (
    new Date(time * 1000).toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      dateStyle: "medium",
      timeStyle: "medium",
    }) + " IST"
  );
}
export async function readInputs(name: FormName): Promise<Inputs> {
  if (name.startsWith("strategy/") || name === "backtest-setup" || name === "walk-forward-setup") {
    const response = await read<object>(name);
    return {
      ...response,
      values: { definition: JSON.stringify(response.values) },
    };
  }
  if (name === "paper")
    return apiRequest(
      "/inputs/paper",
      undefined,
      "Unable to load saved inputs.",
    );
  const response = await read<Record<string, string>>(name);
  if (name === "wfa")
    return {
      ...response,
      values: {
        query: response.values.query ?? "",
        selections: JSON.stringify(response.values.selections ?? {}),
      },
    };
  if (response.values.execution)
    response.values.execution = JSON.stringify(response.values.execution);
  if (response.values.overrides)
    response.values.overrides = JSON.stringify(response.values.overrides);
  return response;
}
export async function saveInputs(name: FormName, form: Inputs, clear = false) {
  const { values, version, base, request } = form;
  if (name === "paper")
    return apiRequest<{ version: number; saved?: number }>(
      "/inputs/paper",
      {
        method: "PUT",
        signal: AbortSignal.timeout(15000),
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...values, version }),
      },
      "Save failed. Your inputs are still here.",
    );
  return write(
    name,
    version,
    clear
      ? null
      : name.startsWith("strategy/") || name === "backtest-setup" || name === "walk-forward-setup"
        ? JSON.parse(values.definition)
        : name === "wfa"
          ? { query: values.query, selections: JSON.parse(values.selections) }
          : values.overrides
            ? {
                ...values,
                overrides: JSON.parse(values.overrides),
                execution: values.execution
                  ? JSON.parse(values.execution)
                  : undefined,
              }
            : values,
    base,
    request,
  );
}
