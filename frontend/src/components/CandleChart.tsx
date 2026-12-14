import { useLayoutEffect, useRef } from "react";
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
};

export function CandleChart({ records, cursor, timezone }: Props) {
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
      fastSMA.applyOptions?.({ color: light ? "#047857" : "#5dfa15" });
    };
    const observer = new MutationObserver(palette);
    observer.observe(document.documentElement, { attributeFilter: ["data-theme"] });
    if (document.documentElement.dataset.theme === "light") palette();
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

    seriesRef.current.setData(visibleBars);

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
  }, [records, cursor, timezone]);

  return (
    <div
      ref={containerRef}
      style={{ width: "100%", height: "100%", borderRadius: 8 }}
    />
  );
}
