import { formatFillPrice } from "@/chart/utils/price";
import type { SeriesMarker, Time } from "lightweight-charts";
import type { BarRecord } from "../../types/BarRecord";
import { toUnixSeconds } from "../utils/time";

export function buildTradeMarkers(
  records: BarRecord[],
  cursor: number,
): SeriesMarker<Time>[] {
  const markers: SeriesMarker<Time>[] = [];
  for (const record of records.slice(0, cursor + 1)) {
    for (const fill of record.executions ?? []) {
      const buy = fill.event === "BUY";
      markers.push({
        time: toUnixSeconds(fill.timestamp),
        position: buy ? "atPriceBottom" : "atPriceTop",
        price: fill.price,
        color: buy ? "#22c55e" : "#ef4444",
        shape: buy ? "arrowUp" : "arrowDown",
        text: `${fill.event} ${fill.quantity} @ ${formatFillPrice(fill.price)}`,
      });
    }
  }
  return markers;
}
