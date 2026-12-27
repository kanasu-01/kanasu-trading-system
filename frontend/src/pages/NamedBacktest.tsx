import { useSearchParams } from "react-router-dom";
import { BacktestScreen } from "@/backtest/BacktestScreen";
import { BacktestPage } from "./BacktestPage";

export default function NamedBacktest() {
  const [query] = useSearchParams();
  // Studies, batches and Strategy shortcuts keep their own configuration page.
  if (query.get("view") === "studies" || query.has("strategy")) return <BacktestPage />;
  return <BacktestScreen />;
}
