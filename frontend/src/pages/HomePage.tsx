import { Link } from "react-router-dom";
import {
  ArrowUpRight,
  ChartCandlestick,
  History,
  Activity,
  PieChart,
} from "lucide-react";
import { AppLayout } from "@/app/AppLayout";

const pages = [
  {
    title: "Backtest",
    path: "/backtest",
    icon: ChartCandlestick,
    description:
      "Test strategies against historical prices and review saved results.",
  },
  {
    title: "Replay",
    path: "/replay",
    icon: History,
    description: "Step through a saved Backtest, candle by candle.",
  },
  {
    title: "Paper Trading",
    path: "/paper",
    icon: Activity,
    description: "Monitor simulated trading sessions and positions.",
  },
  {
    title: "Portfolio",
    path: "/portfolio",
    icon: PieChart,
    description: "Portfolio analytics are coming soon.",
  },
];

export function HomePage() {
  return (
    <AppLayout>
      <main className="welcome">
        <p className="eyebrow">Research dashboard</p>
        <h1>Welcome to Kanasu</h1>
        <p>
          Explore historical results and simulated trading. No real orders are
          placed.
        </p>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 mt-9">
          {pages.map(({ title, icon: Icon, path, description }) => (
            <Link key={path} to={path}>
              <div className="flex items-center justify-between">
                <Icon aria-hidden />
                <ArrowUpRight size={18} />
              </div>
              <h2>{title}</h2>
              <p>{description}</p>
            </Link>
          ))}
        </div>
      </main>
    </AppLayout>
  );
}
