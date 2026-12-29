/**
 * The chart of one setup, for real Paper Trading and Practice. It is the
 * Historical Replay chart: candles, buy and sell arrows, a background behind each
 * trade, the stop and target, rejected orders, and whatever the rules read.
 */
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
  LineStyle,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type SeriesMarker,
  type SeriesType,
  type Time,
} from "lightweight-charts";

import type { ChartCandle, ChartTrade, SetupChart } from "@/api/paperViewApi";
import { marketTime } from "@/lib/display";
import { createKanasuChart } from "./core/createChart";
import { TradeBands } from "./core/tradeBands";
import { formatFillPrice } from "./utils/price";
import { toUnixSeconds as unix } from "./utils/time";

const COLORS = [
  "#38bdf8",
  "#f59e0b",
  "#a78bfa",
  "#f472b6",
  "#2dd4bf",
  "#facc15",
];
const GREEN = "#22c55e";
const RED = "#ef4444";
const AMBER = "#f59e0b";
const PROFIT = "rgba(34,197,94,0.14)";
const LOSS = "rgba(239,68,68,0.14)";
const EVEN = "rgba(148,163,184,0.14)";

interface Wanted {
  key: string;
  type: "Line" | "Histogram";
  pane: number;
  options: object;
  data: { time: Time; value: number }[];
}

/** The candle in which something happened, or -1 when it is not shown. */
function candleAt(candles: ChartCandle[], at: string) {
  const time = unix(at);
  return candles.findIndex(
    (candle) => time >= unix(candle.start) && time < unix(candle.end),
  );
}

const panels = (data: SetupChart) => [
  "price",
  ...new Set(data.lines.map((line) => line.pane).filter((p) => p !== "price")),
];

/** A fixed value the rules compare with, named by the value itself. */
const isLevel = (line: SetupChart["lines"][number]) =>
  line.values.every((value) => String(value) === line.name);

const colorOf = (data: SetupChart, index: number) =>
  isLevel(data.lines[index]) ? "#94a3b8" : COLORS[index % COLORS.length];

const reading = (value: number | null | undefined) =>
  value == null
    ? "none"
    : value.toLocaleString("en-IN", { maximumFractionDigits: 2 });

/**
 * A full-height background behind each candle of a trade: green while the trade
 * is in profit at that candle's close, red while it is in loss.
 */
function shading(candles: ChartCandle[], trades: ChartTrade[]) {
  const colors = new Map<number, string>();
  for (const trade of trades) {
    if (!trade.bought_at || trade.buy_price === null) continue;
    const from = candleAt(candles, trade.bought_at);
    const to = trade.sold_at
      ? candleAt(candles, trade.sold_at)
      : candles.length - 1;
    if (to < 0) continue;
    // A purchase older than the candles shown shades from the first of them.
    const first =
      from >= 0
        ? from
        : unix(trade.bought_at) < unix(candles[0]?.start ?? trade.bought_at)
          ? 0
          : candles.length;
    for (let i = first; i <= to; i += 1) {
      const sold = i === to && trade.sell_price !== null;
      const result = sold
        ? (trade.profit ?? trade.sell_price! - trade.buy_price)
        : candles[i].close - trade.buy_price;
      colors.set(i, result > 0 ? PROFIT : result < 0 ? LOSS : EVEN);
    }
  }
  return [...colors.keys()]
    .sort((a, b) => a - b)
    .map((i) => ({
      time: unix(candles[i].start),
      color: colors.get(i)!,
    }));
}

/** The stop or target, one unbroken stretch at a time. */
function steps(candles: ChartCandle[], field: "stop" | "target"): Wanted[] {
  const found: Wanted[] = [];
  let data: Wanted["data"] = [];
  for (const candle of [...candles, null]) {
    const value = candle?.[field];
    if (candle && value != null) {
      data.push({ time: unix(candle.start), value });
    } else if (data.length) {
      found.push({
        key: `${field} ${String(data[0].time)}`,
        type: "Line",
        pane: 0,
        options: {
          color: field === "stop" ? RED : GREEN,
          lineStyle: LineStyle.Dashed,
          lineWidth: 2,
          pointMarkersVisible: data.length === 1,
        },
        data,
      });
      data = [];
    }
  }
  return found;
}

function wanted(data: SetupChart): Wanted[] {
  const names = panels(data);
  const points = (values: (number | null)[]) =>
    values.flatMap((value, i) =>
      value === null || !data.candles[i]
        ? []
        : [{ time: unix(data.candles[i].start), value }],
    );
  const result: Wanted[] = [];
  if (names.includes("Volume"))
    result.push({
      key: "volume",
      type: "Histogram",
      pane: names.indexOf("Volume"),
      options: { color: "#475569" },
      data: points(data.candles.map((candle) => candle.volume)),
    });
  data.lines.forEach((line, i) =>
    result.push({
      key: `line ${line.pane} ${line.name}`,
      type: "Line",
      pane: names.indexOf(line.pane),
      options: { color: colorOf(data, i), lineWidth: 2 },
      data: points(line.values),
    }),
  );
  return [
    ...result,
    ...steps(data.candles, "stop"),
    ...steps(data.candles, "target"),
  ];
}

/**
 * A label sits under the lowest, or over the highest, of the candles it is as
 * wide as, so that it does not cover them.
 */
function clear(
  candles: ChartCandle[],
  index: number,
  text: string,
  below: boolean,
) {
  const reach = Math.ceil((text.length * 6.5) / 2 / 14);
  const near = candles.slice(Math.max(0, index - reach), index + reach + 1);
  return below
    ? Math.min(...near.map((candle) => candle.low))
    : Math.max(...near.map((candle) => candle.high));
}

function arrows(data: SetupChart): SeriesMarker<Time>[] {
  const refused = (data.rejected ?? []).flatMap((order) => {
    const index = candleAt(data.candles, order.at);
    if (index < 0) return [];
    const text = `${order.side.toUpperCase()} rejected: ${order.reason}`;
    return [
      {
        time: unix(data.candles[index].start),
        position: "atPriceTop" as const,
        price: clear(data.candles, index, text, false),
        color: AMBER,
        shape: "square" as const,
        text,
      },
    ];
  });
  const filled = data.trades
    .flatMap((trade) => [
      { at: trade.bought_at, price: trade.buy_price, buy: true, trade },
      { at: trade.sold_at, price: trade.sell_price, buy: false, trade },
    ])
    .flatMap(({ at, price, buy, trade }) => {
      const index = at ? candleAt(data.candles, at) : -1;
      if (index < 0 || price === null) return [];
      const text =
        `${buy ? "BUY" : "SELL"} ${trade.quantity} @ ${formatFillPrice(price)}` +
        (!buy && trade.reason ? ` · ${trade.reason}` : "");
      return [
        {
          time: unix(data.candles[index].start),
          position: buy ? ("atPriceBottom" as const) : ("atPriceTop" as const),
          price: clear(data.candles, index, text, buy),
          color: buy ? GREEN : RED,
          shape: buy ? ("arrowUp" as const) : ("arrowDown" as const),
          text,
        },
      ];
    });
  return [...filled, ...refused].sort(
    (a, b) => Number(a.time) - Number(b.time),
  );
}

export function TradeChart({
  data,
  onNeedEarlier,
  height = "calc(100vh - 17rem)",
}: {
  data: SetupChart;
  /** How tall the chart is, leaving room for what is shown around it. */
  height?: string;
  /** Scrolling back has left fewer than 50 earlier candles. */
  onNeedEarlier?: () => void;
}) {
  const needEarlier = useRef(onNeedEarlier);
  useEffect(() => {
    needEarlier.current = onNeedEarlier;
  });
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const candles = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const shade = useRef<ISeriesApi<"Custom"> | null>(null);
  const markers = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const drawn = useRef(new Map<string, ISeriesApi<SeriesType>>());
  const [hover, point] = useState<number>();
  const extra = panels(data).length - 1;

  useLayoutEffect(() => {
    if (!host.current) return;
    const api = createKanasuChart(host.current);
    // Added first, so it lies behind the candles. Its scale fills the whole height.
    const behind = api.addCustomSeries(new TradeBands(), {
      priceScaleId: "trades",
      priceLineVisible: false,
      lastValueVisible: false,
      autoscaleInfoProvider: () => ({
        priceRange: { minValue: 0, maxValue: 1 },
      }),
    });
    behind.priceScale?.().applyOptions({ scaleMargins: { top: 0, bottom: 0 } });
    shade.current = behind;
    const series = api.addSeries(CandlestickSeries, {
      upColor: GREEN,
      downColor: RED,
      borderVisible: false,
      wickUpColor: GREEN,
      wickDownColor: RED,
    });
    const palette = () => {
      const light = document.documentElement.dataset.theme === "light";
      const grid = light ? "#e2e8f0" : "#1e293b";
      api.applyOptions({
        layout: {
          background: { color: light ? "#ffffff" : "#0f172a" },
          textColor: light ? "#334155" : "#cbd5f5",
        },
        grid: { vertLines: { color: grid }, horzLines: { color: grid } },
      });
    };
    const observer = new MutationObserver(palette);
    observer.observe(document.documentElement, {
      attributeFilter: ["data-theme"],
    });
    palette();
    api.subscribeCrosshairMove((param) =>
      point(typeof param.time === "number" ? param.time : undefined),
    );
    // range.from counts the candles left of the screen's left edge.
    api.timeScale().subscribeVisibleLogicalRangeChange((range) => {
      if (range && range.from < 50) needEarlier.current?.();
    });
    chart.current = api;
    candles.current = series;
    markers.current = createSeriesMarkers(series, []);
    const held = drawn.current;
    return () => {
      observer.disconnect();
      held.clear();
      api.remove();
      chart.current = null;
    };
  }, []);

  useEffect(() => {
    const api = chart.current;
    if (!api) return;
    candles.current?.setData(
      data.candles.map((candle) => ({
        time: unix(candle.start),
        open: candle.open,
        high: candle.high,
        low: candle.low,
        close: candle.close,
      })),
    );
    shade.current?.setData(shading(data.candles, data.trades));
    const next = wanted(data);
    const keys = new Set(next.map((series) => series.key));
    for (const [key, series] of drawn.current)
      if (!keys.has(key)) {
        api.removeSeries(series);
        drawn.current.delete(key);
      }
    const kinds = { Line: LineSeries, Histogram: HistogramSeries };
    for (const spec of next) {
      let series = drawn.current.get(spec.key);
      if (!series) {
        series = api.addSeries(
          kinds[spec.type],
          { priceLineVisible: false, lastValueVisible: false },
          spec.pane,
        );
        drawn.current.set(spec.key, series);
      }
      series.applyOptions(spec.options);
      series.setData(spec.data);
    }
    api.panes?.().forEach((pane, i) => pane.setStretchFactor(i ? 1 : 3));
    markers.current?.setMarkers(arrows(data));
  }, [data]);

  const index =
    hover === undefined
      ? data.candles.length - 1
      : data.candles.findIndex((candle) => unix(candle.start) === hover);
  const candle = data.candles[index];
  const price = (value: number | null | undefined) =>
    value == null ? "none" : formatFillPrice(value);

  const refused = candle
    ? (data.rejected ?? []).filter(
        (order) => candleAt(data.candles, order.at) === index,
      )
    : [];

  return (
    <section aria-label="Price chart" className="relative text-sm">
      <div
        ref={host}
        role="img"
        aria-label="Candlestick chart with the setup's trades"
        // As tall as the screen allows, and never too small to read.
        style={{ height, minHeight: 360 + extra * 120 }}
        className="w-full"
      />
      {/* Written on the chart, so it takes no lines of its own. */}
      <div className="pointer-events-none absolute left-2 top-1 z-10 max-w-[85%] text-xs tabular-nums">
        {candle && (
          <p>
            {marketTime(candle.start)}
            {candle.forming && " · Forming"} · O {price(candle.open)} · H{" "}
            {price(candle.high)} · L {price(candle.low)} · C{" "}
            {price(candle.close)}
          </p>
        )}
        <ul aria-label="Lines on the chart" className="flex flex-wrap gap-x-3">
          {data.lines.map((line, i) => (
            <li key={line.pane + line.name}>
              <span style={{ color: colorOf(data, i) }}>━ </span>
              {line.name}
              {line.pane !== "price" && ` (${line.pane} panel)`}
              {!isLevel(line) && ` ${reading(line.values[index])}`}
            </li>
          ))}
          <li>
            <span style={{ color: RED }}>┅ </span>Stop
            {candle?.stop != null && ` ${price(candle.stop)}`}
          </li>
          <li>
            <span style={{ color: GREEN }}>┅ </span>Target
            {candle?.target != null && ` ${price(candle.target)}`}
          </li>
        </ul>
        {refused.map((order) => (
          <p key={order.at + order.side} className="text-amber-400">
            {order.side} rejected: {order.reason}
          </p>
        ))}
      </div>
    </section>
  );
}
