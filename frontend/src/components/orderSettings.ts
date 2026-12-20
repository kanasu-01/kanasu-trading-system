import type { OrderEvent } from "./Orders";
import type { BarRecord } from "@/types/BarRecord";
const executionDefaults = {
  resolution: "1m",
  confirmation: "Beyond",
  entry: { unit: "Percent", amount: "0.05" },
  exit: { unit: "Percent", amount: "0.05" },
  liquidate: false,
};
export type Settings = typeof executionDefaults & {
  charges?: import("./FinancialProfiles").Profile;
};
export const defaults: Settings = {
  ...executionDefaults,
  charges: { name: "Verified history", mode: "Verified", schedules: [] },
};
export function fromBars(bars?: BarRecord[] | null) {
  return (
    bars?.flatMap(
      (b) => (b.decision_snapshot?.orders as OrderEvent[] | undefined) ?? [],
    ) ?? []
  );
}

export function compatible(interval: string) {
  const minutes: Record<string, number> = {
    "1m": 1,
    "3m": 3,
    "5m": 5,
    "10m": 10,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "1d": 1440,
  };
  return Object.keys(minutes).filter(
    (k) => minutes[interval] % minutes[k] === 0,
  );
}
