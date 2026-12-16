import { marketTime } from "@/lib/display";
import { formatFillPrice } from "@/chart/utils/price";
import { useMemo, useState, useLayoutEffect, useRef } from "react";
import { toUnixSeconds } from "../chart/utils/time";
import { createKanasuChart } from "../chart/core/createChart";
import { buildFastSMAData, buildSlowSMAData } from "../chart/indicators/sma";
import { buildTradeMarkers } from "../chart/markers/tradeMarkers";
import { createSeriesMarkers } from "lightweight-charts";
import { renderTradeZones } from "../chart/overlays/tradeZones";

import type {
  IChartApi,
  ISeriesMarkersPluginApi,
  Time,
  ISeriesApi,
  CandlestickData,
} from "lightweight-charts";
import type { BarRecord } from "../types/BarRecord";
type Props = {
  records: BarRecord[];
  cursor: number;
  timezone?: string;
  timeframe?: string;
};

export function CandleChart({ records, cursor, timezone, timeframe }: Props) {
  const [fast, showFast] = useState(true);
  const [slow, showSlow] = useState(true);
  const [hover, point] = useState<number>();
  const byTime = useMemo(() => {
    const bars = new Map<number, BarRecord>();
    for (let i = 0; i <= cursor && i < records.length; i++)
      bars.set(toUnixSeconds(records[i].timestamp), records[i]);
    return bars;
  }, [records, cursor]);
  const bar = hover == null ? records[cursor] : byTime.get(hover);
  const interval = /^(\d+)(m|h|d)$/i.exec(timeframe ?? "");
  const step = interval
    ? Number(interval[1]) *
      ({ m: 60, h: 3600, d: 86400 }[interval[2].toLowerCase()] ?? 0)
    : 0;
  const interrupted = useMemo(() => {
    if (!step) return false;
    let last: number | undefined;
    for (const current of byTime.keys()) {
      if (last !== undefined && current - last > step) return true;
      last = current;
    }
    return false;
  }, [step, byTime]);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const markerRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const fastSMARef = useRef<ISeriesApi<"Line"> | null>(null);
  const slowSMARef = useRef<ISeriesApi<"Line"> | null>(null);
  const tradeAreasRef = useRef<ISeriesApi<"Area">[]>([]);

  // -----------------------------------------
  // Create chart ONCE
  // -----------------------------------------
  useLayoutEffect(() => {
    if (!containerRef.current) return;

    const { chart, candleSeries, fastSMA, slowSMA } = createKanasuChart(
      containerRef.current,
      timezone,
    );

    const palette = () => {
      const light = document.documentElement.dataset.theme === "light";
      const grid = light ? "#e2e8f0" : "#1e293b";
      chart.applyOptions?.({
        layout: {
          background: { color: light ? "#ffffff" : "#0f172a" },
          textColor: light ? "#334155" : "#cbd5f5",
        },
        grid: { vertLines: { color: grid }, horzLines: { color: grid } },
      });
      fastSMA.applyOptions({ color: light ? "#047857" : "#5dfa15" });
      slowSMA.applyOptions({
        lineStyle: 2,
        color: light ? "#6336bc" : "#bc9bff",
      });
      candleSeries.applyOptions({
        upColor: light ? "#007563" : "#22c55e",
        downColor: light ? "#b91c1c" : "#fc7575",
        wickUpColor: light ? "#007563" : "#22c55e",
        wickDownColor: light ? "#b91c1c" : "#fc7575",
      });
    };
    const observer = new MutationObserver(palette);
    observer.observe(document.documentElement, {
      attributeFilter: ["data-theme"],
    });
    palette();
    chart.subscribeCrosshairMove((param) =>
      point(typeof param.time === "number" ? param.time : undefined),
    );
    chartRef.current = chart;
    markerRef.current = createSeriesMarkers(candleSeries, []);
    seriesRef.current = candleSeries;
    fastSMARef.current = fastSMA;
    slowSMARef.current = slowSMA;

    return () => {
      observer.disconnect();
      tradeAreasRef.current = [];
      markerRef.current?.detach();
      chart.remove();
    };
  }, [timezone]);

  // -----------------------------------------
  useLayoutEffect(() => {
    fastSMARef.current?.applyOptions({ visible: fast });
    slowSMARef.current?.applyOptions({ visible: slow });
  }, [fast, slow, timezone]);
  // Update candles as replay advances
  // -----------------------------------------
  useLayoutEffect(() => {
    if (!seriesRef.current) return;

    const visibleBars: CandlestickData[] = records
      .slice(0, cursor + 1)
      .map((r) => ({
        time: toUnixSeconds(r.timestamp),
        open: r.open,
        high: r.high,
        low: r.low,
        close: r.close,
      }));

    // A whitespace point preserves the break without fabricating prices.
    seriesRef.current.setData(
      visibleBars.flatMap((bar, i) => {
        const last = visibleBars[i - 1];
        return step && last && Number(bar.time) - Number(last.time) > step
          ? [{ time: (Number(last.time) + step) as Time }, bar]
          : [bar];
      }),
    );

    //------------------------------------------
    // Update SMAs as replay advances
    //------------------------------------------

    if (fastSMARef.current && slowSMARef.current) {
      const fastSMAData = buildFastSMAData(records, cursor);

      const slowSMAData = buildSlowSMAData(records, cursor);

      fastSMARef.current.setData(fastSMAData);
      slowSMARef.current.setData(slowSMAData);
    }

    //------------------------------------------
    // Highlight trade zones
    //------------------------------------------

    if (chartRef.current) {
      renderTradeZones(chartRef.current, records, cursor, tradeAreasRef);
    }

    const markers = buildTradeMarkers(records, cursor);

    markerRef.current?.setMarkers(markers);
  }, [records, cursor, timezone, step]);

  const price = (v?: number | null) => (v == null ? "N/A" : formatFillPrice(v));
  function zoom(factor: number) {
    const scale = chartRef.current?.timeScale();
    if (scale)
      scale.applyOptions({
        barSpacing: Math.min(
          100,
          Math.max(1, scale.options().barSpacing * factor),
        ),
      });
  }
  return (
    <section aria-label="Recorded price chart" className="space-y-2 text-sm">
      <div className="actions">
        <strong>Price (INR) · {timezone ?? "Asia/Kolkata"}</strong>
        <label>
          <input
            type="checkbox"
            checked={fast}
            onChange={() => showFast(!fast)}
          />{" "}
          <span className="chart-key" /> Fast SMA
        </label>
        <label>
          <input
            type="checkbox"
            checked={slow}
            onChange={() => showSlow(!slow)}
          />{" "}
          <span className="chart-key slow" /> Slow SMA
        </label>
        <button onClick={() => zoom(1.4)}>Zoom in</button>
        <button onClick={() => zoom(1 / 1.4)}>Zoom out</button>
        <button
          onClick={() => {
            chartRef.current
              ?.priceScale("right")
              .applyOptions({ autoScale: true });
            chartRef.current?.timeScale().fitContent();
            point(undefined);
          }}
        >
          Reset chart
        </button>
      </div>
      {interrupted && (
        <p>
          Time gaps between recorded candles may include closed sessions or
          missing data. No prices are estimated.
        </p>
      )}
      <div
        ref={containerRef}
        className="w-full h-72"
        role="img"
        aria-label="Candlestick chart of revealed prices. Use the candle controls to inspect values."
      />
      {!bar && hover != null && <p>{marketTime(hover)} · No recorded candle</p>}
      {bar && (
        <p className="tabular-nums">
          {marketTime(bar.timestamp)} · Open {price(bar.open)} · High{" "}
          {price(bar.high)} · Low {price(bar.low)} · Close {price(bar.close)} ·
          Volume {bar.volume?.toLocaleString("en-IN") ?? "N/A"}
          {fast && " · Fast SMA " + price(bar.decision_snapshot.fast_sma)}
          {slow && " · Slow SMA " + price(bar.decision_snapshot.slow_sma)}
        </p>
      )}
    </section>
  );
}
