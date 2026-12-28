import type { Time, SeriesType, SeriesMarker } from "lightweight-charts";
import type { PaperPositionSnapshot } from "@/types/paperTrading";
import type { ConfirmedExecution } from "@/types/BarRecord";
import { toUnixSeconds as unix } from "./utils/time";
import { type Style, type Point, catalogue, fmt } from "./model";
export const overlays = ["EMA", "SMA", "Bollinger", "VWAP", "Supertrend"];
type Datum = {
  time: Time;
  value: number;
  open?: number;
  high?: number;
  low?: number;
  close?: number;
  color?: string;
};
export type Line = {
  kind: SeriesType;
  pane: number;
  color: string;
  points: Datum[];
  dash?: number;
  zone?: boolean;
  title?: string;
};
export const blank = "#00000000";

export function eventName(fill: ConfirmedExecution) {
  if (fill.event === "TARGET_EXIT") return "Take-profit";
  if (fill.event === "STOP_EXIT") return "Stop exit";
  if (fill.action) return fill.action;
  return fill.event === "BUY" ? "Long entry" : "Exit";
}
export function geometry(
  rows: Point[],
  style: Style,
  symbol: string,
  light: boolean,
  position?: PaperPositionSnapshot | null,
) {
  const lines: Line[] = [];
  const markers: SeriesMarker<Time>[] = [];
  let panes = 1;
  const up = light ? "#007563" : "#32ce9b",
    down = light ? "#b91c1c" : "#fc7575";
  function add(
    kind: SeriesType,
    pane: number,
    color: string,
    read: (r: Point) => number | null | undefined,
    dash = 0,
    title?: string,
  ) {
    let line: Line | undefined;
    let last: Line | undefined;
    for (const row of rows) {
      const value = read(row);
      if (row.breakBefore || value == null || row.state === "Incomplete")
        line = undefined;
      if (value == null || row.state === "Incomplete") continue;
      if (!line) {
        line = { kind, pane, color, points: [], dash };
        lines.push(line);
        last = line;
      }
      const data: Datum = { time: unix(row.start), value };
      if (kind === "Bar" || kind === "Candlestick")
        Object.assign(data, {
          open: row.open,
          high: row.high,
          low: row.low,
          close: row.close,
          color: row.close >= row.open ? up : down,
        });
      line.points.push(data);
    }
    if (last) last.title = title;
  }
  add(style.kind, 0, light ? "#185cbd" : "#60a5fa", (r) => r.close);
  const priceSegments = lines.length;
  const volume =
    style.volume ||
    style.studies.some((s) => s.visible && s.name === "Volume MA");
  const vp = volume ? panes++ : 0;
  if (volume) add("Histogram", vp, "#6984a3", (r) => r.volume, 0, "Volume");
  if (style.oi) add("Line", panes++, "#ac7acd", (r) => r.interest, 0, "OI");
  style.studies.forEach((s, i) => {
    if (!s.visible) return;
    const pane = overlays.includes(s.name)
      ? 0
      : s.name === "Volume MA"
        ? vp
        : panes++;
    catalogue[s.name][3].forEach((label, j) =>
      add(
        label === "Histogram" ? "Histogram" : "Line",
        pane,
        s.color,
        (r) => r.values[i]?.[j],
        j,
        pane > 0 && j === 0 ? s.name : undefined,
      ),
    );
  });
  if (style.fast)
    add("Line", 0, up, (r) => r.records?.at(-1)?.decision_snapshot.fast_sma);
  if (style.slow)
    add(
      "Line",
      0,
      light ? "#6336bc" : "#bc9bff",
      (r) => r.records?.at(-1)?.decision_snapshot.slow_sma,
      2,
    );
  if (style.markers) {
    for (const key of [
      "stop_price",
      "target_price",
      "trailing_stop",
      "entry_price",
    ]) {
      add(
        "Line",
        0,
        key === "target_price" ? up : down,
        (r) => {
          const bar = r.records?.at(-1);
          const v = bar?.decision_snapshot[key];
          if (typeof v === "number") return v;
          if (position && unix(r.start) >= unix(position.entry_time)) {
            if (key === "stop_price") return position.stop_price ?? undefined;
            if (key === "entry_price") return position.entry_price;
          }
        },
        2,
      );
    }
  }
  let held: Datum[] = [];
  let outcome: number | null = 0;
  let units = 0;
  for (const r of rows) {
    const time = unix(r.start);
    if (r.breakBefore) {
      markers.push({
        time,
        position: "aboveBar",
        shape: "square",
        color: light ? "#904100" : "#ffb65c",
        text: "Time gap",
      });
    }
    if (r.breakBefore || r.state === "Incomplete") {
      held = [];
      units = 0;
    }
    if (
      position &&
      style.markers &&
      unix(position.entry_time) >= time &&
      unix(position.entry_time) < unix(r.end)
    )
      markers.push({
        time,
        position: "atPriceMiddle",
        price: position.entry_price,
        shape: "circle",
        color: up,
        text: position.direction + " entry",
      });
    for (const bar of r.records ?? []) {
      if (style.signals && bar.signal) {
        const buy = bar.signal === "BUY";
        markers.push({
          time,
          position: buy ? "belowBar" : "aboveBar",
          shape: buy ? "arrowUp" : "arrowDown",
          color: buy ? up : down,
          text: bar.signal + " signal",
        });
      }
      for (const fill of bar.executions ?? []) {
        if (symbol && fill.symbol !== symbol) continue;
        const entry = fill.action
          ? fill.action === "Long entry" || fill.action === "Short entry"
          : fill.event === "BUY";
        if (style.markers)
          markers.push({
            time,
            position: entry ? "atPriceBottom" : "atPriceTop",
            price: fill.price,
            shape: entry ? "circle" : "square",
            color: entry ? up : down,
            text: eventName(fill) + " " + fmt(fill.price),
          });
        if (entry) {
          units += fill.quantity;
          if (!held.length) {
            held = [{ time, value: fill.price }];
            outcome = 0;
          }
        } else if (held.length) {
          units -= fill.quantity;
          outcome =
            fill.net_pnl == null || outcome === null
              ? null
              : outcome + fill.net_pnl;
          if (units <= 0) {
            if (style.zones && held[0].time !== time && outcome != null) {
              const color =
                outcome > 0
                  ? "#16a34a33"
                  : outcome < 0
                    ? "#ef444433"
                    : "#94a3b833";
              lines.push({
                kind: "Area",
                pane: 0,
                color,
                points: [...held, { time, value: fill.price }],
                zone: true,
              });
            }
            held = [];
            units = 0;
          }
        }
      }
    }
    if (held.length && held.at(-1)?.time !== time)
      held.push({ time, value: r.close });
  }
  if (
    style.markers &&
    held.length &&
    !rows.at(-1)?.records?.at(-1)?.decision_snapshot.entry_price
  )
    add(
      "Line",
      0,
      up,
      (r) => (unix(r.start) >= Number(held[0].time) ? held[0].value : null),
      2,
    );
  return { lines, markers, panes, priceSegments };
}
