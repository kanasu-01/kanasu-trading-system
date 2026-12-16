import { toUnixSeconds } from "@/chart/utils/time";

const ist = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});
export function marketTime(value?: number | string | null) {
  if (value == null || value === "") return "Unknown";
  const seconds = typeof value === "number" ? value : toUnixSeconds(value);
  return Number.isFinite(seconds)
    ? ist.format(seconds * 1000) + " IST"
    : "Unknown";
}
const currency = {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
} as const;
const amount = new Intl.NumberFormat("en-IN", currency);
const change = new Intl.NumberFormat("en-IN", {
  ...currency,
  signDisplay: "exceptZero",
});
const percent = new Intl.NumberFormat("en-IN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
  signDisplay: "exceptZero",
});
type Value = number | null | undefined;
export function money(n: Value) {
  return n != null && Number.isFinite(n) ? amount.format(n) : "N/A";
}
export function gain(n: Value) {
  return n != null && Number.isFinite(n) ? change.format(n) : "N/A";
}
export function rate(n: Value) {
  return n != null && Number.isFinite(n) ? percent.format(n) + "%" : "N/A";
}
