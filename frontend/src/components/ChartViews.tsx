import { lazy, Suspense, type ComponentProps } from "react";

const load = () => import("./CandleChart");
const Market = lazy(() => load().then((m) => ({ default: m.IndianMarkets })));
const Chart = lazy(() => load().then((m) => ({ default: m.CandleChart })));

const Trading = lazy(() =>
  import("@/chart/TradeChart").then((m) => ({ default: m.TradeChart })),
);

export function TradeChart(props: ComponentProps<typeof Trading>) {
  return (
    <Suspense fallback={null}>
      <Trading {...props} />
    </Suspense>
  );
}
export function IndianMarkets() {
  return (
    <Suspense fallback={null}>
      <Market />
    </Suspense>
  );
}
export function CandleChart(props: ComponentProps<typeof Chart>) {
  return (
    <Suspense fallback={null}>
      <Chart {...props} />
    </Suspense>
  );
}
