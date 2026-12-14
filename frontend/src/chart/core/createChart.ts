// src/chart/core/createChart.ts

import {
  createChart,
  TickMarkType,
  CandlestickSeries,
  LineSeries,
} from "lightweight-charts";

import type { IChartApi, Time, ISeriesApi } from "lightweight-charts";

type ChartResult = {
  chart: IChartApi;
  candleSeries: ISeriesApi<"Candlestick">;
  fastSMA: ISeriesApi<"Line">;
  slowSMA: ISeriesApi<"Line">;
};

export function createKanasuChart(
  container: HTMLDivElement,
  timeZone = "Asia/Kolkata",
): ChartResult {
  const clock = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
  });
  const date = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
  const chart = createChart(container, {
    autoSize: true,
    localization: {
      timeFormatter: (time: Time) => {
        const ms = Number(time) * 1000;
        return date.format(ms) + " " + clock.format(ms) + " " + timeZone;
      },
    },
    width: container.clientWidth,
    height: container.clientHeight,

    layout: {
      background: { color: "#0f172a" },
      textColor: "#cbd5f5",
    },

    grid: {
      vertLines: { color: "#1e293b" },
      horzLines: { color: "#1e293b" },
    },

    timeScale: {
      timeVisible: true,
      rightOffsetPixels: 110,
      barSpacing: 18,
      tickMarkFormatter: (time: Time, type: TickMarkType) => {
        const ms = Number(time) * 1000;
        return type >= TickMarkType.Time ? clock.format(ms) : date.format(ms);
      },
      secondsVisible: false,
    },
  });

  const candleSeries = chart.addSeries(CandlestickSeries, {
    upColor: "#22c55e",
    downColor: "#ef4444",
    borderVisible: false,
    wickUpColor: "#22c55e",
    wickDownColor: "#ef4444",
  });

  const fastSMA = chart.addSeries(LineSeries, {
    color: "#5dfa15",
    lineWidth: 2,
  });

  const slowSMA = chart.addSeries(LineSeries, {
    color: "#7a4ae0",
    lineWidth: 2,
  });

  return {
    chart,
    candleSeries,
    fastSMA,
    slowSMA,
  };
}
