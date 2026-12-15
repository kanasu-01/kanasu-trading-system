import { createContext } from "react";

export type Condition =
  | "Operational"
  | "Degraded"
  | "Unavailable"
  | "Recovering"
  | "Inactive"
  | "Unknown";
export type Service = {
  name: string;
  state: Condition;
  detail: string;
  last: number | null;
};
export type Status = { checked: number; services: Service[] };
export const system = "/settings/system";
export const logs = system + "/logs";
export const date = (time?: number | null) =>
  time ? new Date(time * 1000).toLocaleString() : "Unknown";
export const System = createContext<{
  status?: Status;
  state: Condition;
  offline: boolean;
  stale: boolean;
  busy: boolean;
  refresh: () => void;
}>({
  state: "Unknown",
  offline: false,
  stale: false,
  busy: false,
  refresh: () => {},
});
