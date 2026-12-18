import { lazy, Suspense, type ComponentProps } from "react";

const load = () => import("./CandleChart");
const Market = lazy(() => load().then((m) => ({ default: m.IndianMarkets })));
const Paper = lazy(() => load().then((m) => ({ default: m.PaperChart })));
const Chart = lazy(() => load().then((m) => ({ default: m.CandleChart })));

export function IndianMarkets() {
  return (
    <Suspense fallback={null}>
      <Market />
    </Suspense>
  );
}
export function PaperChart(props: ComponentProps<typeof Paper>) {
  return (
    <Suspense fallback={null}>
      <Paper {...props} />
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
