export const levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"];
export type Entry = {
  id: number;
  timestamp: number;
  severity: string;
  module: string;
  environment: string;
  strategy: string | null;
  request: string | null;
  activity: string | null;
  code: string;
  message: string;
  incident: string | null;
  service: string;
  status: string | null;
  acknowledged: number | null;
};
type Incident = {
  id: string;
  message: string;
  activity: string | null;
  strategy: string | null;
  status: string;
  acknowledged: number;
  critical: number;
  updated: number;
};
export type Result = {
  records: Entry[];
  incidents: Incident[];
  more: boolean;
  storage: {
    days: Record<string, number>;
    capacity: number;
    bytes: number;
    free: number;
    low: boolean;
    evicted: boolean;
    coverage: {
      severity: string;
      oldest: number;
      newest: number;
      records: number;
    }[];
  };
  debug: Record<string, number>;
  failed: boolean;
  dropped: number;
};

// Only the server's diagnostic projection is eligible for rendering or sharing.
const columns = [
  "id",
  "timestamp",
  "severity",
  "module",
  "service",
  "environment",
  "request",
  "activity",
  "strategy",
  "revision",
  "instrument",
  "notification",
  "operation",
  "http_status",
  "category",
  "line",
  "code",
  "message",
  "incident",
  "status",
  "acknowledged",
];
export function project(entry: Entry) {
  return Object.fromEntries(
    columns.map((key) => [
      key,
      key === "timestamp"
        ? new Date(entry.timestamp * 1000).toISOString()
        : (entry[key as keyof Entry] ?? null),
    ]),
  );
}
export function format(records: Entry[], kind: string) {
  const items = records.map(project);
  if (kind === "json") return JSON.stringify(items, null, 2);
  if (kind === "csv") {
    const cell = (v: unknown) => {
      const raw = String(v ?? "");
      return (
        '"' +
        (/^[\s=+@-]/.test(raw) ? "'" : "") +
        raw.replaceAll('"', '""') +
        '"'
      );
    };
    return [
      columns.join(","),
      ...items.map((item) => columns.map((k) => cell(item[k])).join(",")),
    ].join("\r\n");
  }
  return items
    .map((item) =>
      Object.entries(item)
        .map(([k, v]) => k + " · " + (v ?? "—"))
        .join("\n"),
    )
    .join("\n\n");
}
