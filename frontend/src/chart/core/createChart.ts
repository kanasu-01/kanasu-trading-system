// src/chart/core/createChart.ts

import { createChart, TickMarkType } from "lightweight-charts";

import type { IChartApi, Time } from "lightweight-charts";

export function createKanasuChart(
  container: HTMLDivElement,
  timeZone = "Asia/Kolkata",
): IChartApi {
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

  return chart;
}
