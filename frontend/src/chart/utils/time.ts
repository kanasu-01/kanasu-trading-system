// src/chart/utils/time.ts

import type { UTCTimestamp } from "lightweight-charts";

export function toUnixSeconds(iso: string): UTCTimestamp {
  // Historical cash-market fixtures can also carry naive Indian local times.
  const timestamp = /Z$|[+-]\d{2}:?\d{2}$/.test(iso) ? iso : iso + "+05:30";
  return Math.floor(new Date(timestamp).getTime() / 1000) as UTCTimestamp;
}
