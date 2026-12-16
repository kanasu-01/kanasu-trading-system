import { Link } from "react-router-dom";
import { AppLayout } from "@/app/AppLayout";
import { ResearchActivities } from "@/components/ResearchActivities";

export function WfaPage() {
  return (
    <AppLayout>
      <main className="workspace-page">
        <p className="eyebrow">Historical research</p>
        <h1 className="text-3xl font-bold my-2">Walk-Forward Analysis (WFA)</h1>
        <p>
          Evaluate eligible trials across successive historical windows. A
          recorded qualification does not guarantee permission to start. The
          server checks current eligibility and evidence again at launch.
        </p>
        <p className="my-3">
          <Link className="diagnostic-link" to="/backtest">
            Backtesting
          </Link>{" "}
          · For simulation on incoming market data, open{" "}
          <Link className="diagnostic-link" to="/paper">
            Paper Trading
          </Link>
          .
        </p>
        <ResearchActivities wfa submitted="" />
      </main>
    </AppLayout>
  );
}
