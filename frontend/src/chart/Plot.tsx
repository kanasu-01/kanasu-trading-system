import { useRef, useLayoutEffect, useState } from "react";
import {
  AreaSeries,
  BarSeries,
  CandlestickSeries,
  LineSeries,
  HistogramSeries,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type SeriesType,
} from "lightweight-charts";
import { createKanasuChart } from "./core/createChart";
import { toUnixSeconds as unix } from "./utils/time";
import { type Style, type Point } from "./model";
import type { PaperPositionSnapshot } from "@/types/paperTrading";

import { geometry, type Line, blank, overlays } from "./geometry";
function make(chart: IChartApi, l: Line) {
  const data = {
    priceLineVisible: false,
    lastValueVisible: Boolean(l.title),
    title: l.title ?? "",
  };
  const options = {
    ...data,
    color: l.color,
    lineWidth: 2 as const,
    lineStyle: l.dash,
    pointMarkersVisible: l.points.length === 1,
  };
  switch (l.kind) {
    case "Candlestick":
      return chart.addSeries(
        CandlestickSeries,
        {
          ...data,
          borderVisible: false,
          wickUpColor: "#089981",
          wickDownColor: "#cf4242",
        },
        l.pane,
      );
    case "Bar":
      return chart.addSeries(BarSeries, data, l.pane);
    case "Area":
      return chart.addSeries(
        AreaSeries,
        {
          ...options,
          lineColor: l.zone ? blank : l.color,
          topColor: l.zone ? l.color : l.color + "55",
          bottomColor: l.zone ? l.color : blank,
        },
        l.pane,
      );
    case "Histogram":
      return chart.addSeries(
        HistogramSeries,
        { ...data, color: l.color },
        l.pane,
      );
    default:
      return chart.addSeries(LineSeries, options, l.pane);
  }
}

type Props = {
  rows: Point[];
  style: Style;
  symbol: string;
  position?: PaperPositionSnapshot | null;
  inspect: (time?: number) => void;
  select: (time: number) => void;
  resize: (sizes: number[]) => void;
  expanded: boolean;
  compact?: boolean;
};

export function Plot({
  rows,
  style,
  symbol,
  position,
  inspect,
  select,
  resize,
  expanded,
  compact,
}: Props) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const [light, theme] = useState(
    document.documentElement.dataset.theme === "light",
  );
  const markersInUse = useRef<{ detach: () => void }[]>([]);
  const active = useRef<{ series: ISeriesApi<SeriesType>; data: Line }[]>([]);
  const callbacks = useRef({ inspect, select, resize });
  useLayoutEffect(() => {
    callbacks.current = { inspect, select, resize };
  });
  useLayoutEffect(() => {
    const api = createKanasuChart(host.current!);
    chart.current = api;
    if (compact)
      api.applyOptions({
        rightPriceScale: { visible: false },
        timeScale: { visible: false, rightOffsetPixels: 0 },
        handleScroll: false,
        handleScale: false,
      });
    const observer = new MutationObserver(() =>
      theme(document.documentElement.dataset.theme === "light"),
    );
    observer.observe(document.documentElement, {
      attributeFilter: ["data-theme"],
    });
    api.subscribeCrosshairMove((p) =>
      callbacks.current.inspect(p.time ? Number(p.time) : undefined),
    );
    api.subscribeClick((p) => {
      if (p.time) callbacks.current.select(Number(p.time));
    });
    return () => {
      observer.disconnect();
      // Detach before destroying the library chart, even if React runs
      // the chart cleanup before the series cleanup.
      markersInUse.current.splice(0).forEach((plugin) => plugin.detach());
      active.current = [];
      chart.current = null;
      api.remove();
    };
  }, [compact]);
  useLayoutEffect(() => {
    const api = chart.current!;
    const grid = light ? "#e2e8f0" : "#1e293b";
    api.applyOptions({
      layout: {
        background: { color: light ? "#ffffff" : "#0f172a" },
        textColor: light ? "#334155" : "#cbd5f5",
        panes: {
          separatorColor: light ? "#94a3b8" : "#475569",
          enableResize: true,
        },
      },
      grid: { vertLines: { color: grid }, horzLines: { color: grid } },
    });
    const { lines, markers, priceSegments } = geometry(
      rows,
      style,
      symbol,
      light,
      position,
    );
    const prev = active.current;
    const shared =
      prev.length === lines.length &&
      lines.every((l, i) => {
        const p = prev[i].data;
        return (
          l.pane === p.pane &&
          l.kind === p.kind &&
          l.color === p.color &&
          l.title === p.title &&
          l.dash === p.dash &&
          l.zone === p.zone &&
          (l.points.length === 1) === (p.points.length === 1)
        );
      });
    const range = api.timeScale().getVisibleRange();
    if (!shared)
      for (const p of prev.slice().reverse()) api.removeSeries(p.series);
    active.current = lines.map((l, i) => {
      const series = shared
        ? prev[i].series
        : (make(api, l) as ISeriesApi<SeriesType>);
      const old = shared ? prev[i].data.points : [];
      const incremental =
        old.length > 0 &&
        l.points.length >= old.length &&
        old[old.length - 1].time === l.points[old.length - 1].time &&
        old
          .slice(0, -1)
          .every(
            (p, j) =>
              p.time === l.points[j].time &&
              p.value === l.points[j].value &&
              p.open === l.points[j].open &&
              p.high === l.points[j].high &&
              p.low === l.points[j].low,
          );
      if (incremental) {
        for (let j = old.length - 1; j < l.points.length; j++)
          series.update(l.points[j]);
      } else series.setData(l.points);
      return { series, data: l };
    });
    if (!shared && lines.length) {
      api
        .panes()
        .forEach((p, i) =>
          p.setStretchFactor(style.sizes[i] ?? (i === 0 ? 3 : 1)),
        );
      if (
        range &&
        Number(range.to) > Number(range.from) &&
        Number(range.from) <= unix(rows.at(-1)!.start) &&
        Number(range.to) >= unix(rows[0].start)
      )
        api.timeScale().setVisibleRange(range);
      else api.timeScale().fitContent();
    }
    if (compact) api.timeScale().fitContent();
    // A marker belongs to the observed segment containing its timestamp.
    // Never let the renderer snap it back to the last price before a gap.
    let index = 0;
    const plugins = active.current
      .slice(0, priceSegments)
      .flatMap(({ series, data }) => {
        const first = Number(data.points[0].time),
          last = Number(data.points.at(-1)!.time);
        while (index < markers.length && Number(markers[index].time) < first)
          index++;
        const begin = index;
        while (index < markers.length && Number(markers[index].time) <= last)
          index++;
        return begin < index
          ? [createSeriesMarkers(series, markers.slice(begin, index))]
          : [];
      });
    markersInUse.current = plugins;
    return () => plugins.splice(0).forEach((plugin) => plugin.detach());
  }, [rows, style, symbol, light, position, compact]);
  const extra =
    style.studies.filter(
      (s) => s.visible && !overlays.includes(s.name) && s.name !== "Volume MA",
    ).length +
    Number(
      style.volume ||
        style.studies.some((s) => s.visible && s.name === "Volume MA"),
    ) +
    Number(style.oi);
  function zoom(factor: number) {
    const s = chart.current!.timeScale();
    s.applyOptions({
      barSpacing: Math.max(1, Math.min(100, s.options().barSpacing * factor)),
    });
  }
  return (
    <>
      {!compact && (
        <div className="tools">
          <button onClick={() => zoom(1.4)}>Zoom in</button>
          <button onClick={() => zoom(1 / 1.4)}>Zoom out</button>
          <button
            onClick={() => {
              chart
                .current!.panes()
                .forEach((p) =>
                  p.priceScale("right").applyOptions({ autoScale: true }),
                );
              chart.current!.timeScale().fitContent();
              inspect();
            }}
          >
            Reset chart
          </button>
        </div>
      )}
      <div
        ref={host}
        role="img"
        aria-label="Market prices. Numerical observations follow the chart."
        style={{
          width: "100%",
          height: compact
            ? 90
            : (expanded ? Math.max(360, innerHeight * 0.6) : 310) + extra * 148,
        }}
        onPointerUp={() => {
          const sizes = chart.current!.panes().map((p) => p.getHeight());
          if (
            sizes.length > 1 &&
            sizes.every((n) => n > 0) &&
            sizes.join() !== style.sizes.join()
          )
            resize(sizes);
        }}
      />
    </>
  );
}
