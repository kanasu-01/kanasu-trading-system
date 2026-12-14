// src/chart/overlays/tradeZones.ts

import { AreaSeries } from "lightweight-charts";

import type { IChartApi, ISeriesApi } from "lightweight-charts";

import type { BarRecord } from "../../types/BarRecord";

import { toUnixSeconds } from "../utils/time";

export function renderTradeZones(
  chart: IChartApi,
  records: BarRecord[],
  cursor: number,
  tradeAreasRef: React.MutableRefObject<ISeriesApi<"Area">[]>,
) {
  // remove old areas
  tradeAreasRef.current.forEach((series) => {
    chart.removeSeries(series);
  });

  tradeAreasRef.current = [];

  let points: { time: ReturnType<typeof toUnixSeconds>; value: number }[] = [];
  for (const bar of records.slice(0, cursor + 1)) {
    const time = toUnixSeconds(bar.timestamp);
    if (!bar.executions?.length && points.length)
      points.push({ time, value: bar.close });
    for (const fill of bar.executions ?? []) {
      if (fill.event === "BUY") {
        points = [{ time, value: fill.price }];
      } else if (points.length && fill.net_pnl !== null) {
        // Same-candle round trips have two markers but no interval to shade.
        if (points[0].time !== time) {
          points.push({ time, value: fill.price });
          const color =
            fill.net_pnl > 0
              ? "rgba(34,197,94,0.18)"
              : fill.net_pnl < 0
                ? "rgba(239,68,68,0.18)"
                : "rgba(148,163,184,0.18)";
          const area = chart.addSeries(AreaSeries, {
            topColor: color,
            bottomColor: color,
            lineVisible: false,
            priceLineVisible: false,
            lastValueVisible: false,
          });
          area.setData(points);
          tradeAreasRef.current.push(area);
        }
        points = [];
      }
    }
  }
}
