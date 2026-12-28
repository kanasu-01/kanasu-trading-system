export const sections = [
  { id: "start", name: "Start Walk-Forward" },
  { id: "progress", name: "Track Progress" },
  { id: "past", name: "Past Results" },
  { id: "overview", name: "Overview", result: true },
  { id: "windows", name: "Windows", result: true },
  { id: "equity", name: "Equity & Drawdown", result: true },
  { id: "trades", name: "Trades", result: true },
  { id: "orders", name: "Orders", result: true },
  { id: "data", name: "Data & Assumptions", result: true },
  { id: "details", name: "Details", result: true },
  { id: "tools", name: "More Tools" },
] as const;

export type Section = (typeof sections)[number]["id"];
export const isSection = (value: string | null): value is Section =>
  sections.some((s) => s.id === value);
export const showsResult = (id?: Section) =>
  sections.some((s) => s.id === id && "result" in s);
