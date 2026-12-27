import { createContext, useEffect, useState } from "react";
import {
  Database,
  Workflow,
  ChartCandlestick,
  Activity,
  LayoutDashboard,
  Settings,
  ChartSpline,
  SlidersHorizontal,
} from "lucide-react";
import { system, logs } from "@/diagnostics/system";

export const destinations: {
  group: string;
  items: {
    path: string;
    name: string;
    icon: typeof Activity;
    description?: string;
  }[];
}[] = [
  {
    group: "Home",
    items: [{ path: "/", name: "Dashboard", icon: LayoutDashboard }],
  },
  {
    group: "Preparation",
    items: [
      { path: "/market", name: "Market Data", icon: Database },
      { path: "/strategies", name: "Strategies", icon: Workflow },
    ],
  },
  {
    group: "Primary activities",
    items: [
      {
        path: "/backtest",
        name: "Backtesting",
        icon: ChartCandlestick,
        description:
          "Test strategies on historical prices, review saved results and replay each candle.",
      },
      {
        path: "/wfa",
        name: "Walk-Forward Analysis",
        icon: ChartSpline,
        description:
          "Check how eligible trials perform across successive historical windows.",
      },
      {
        path: "/paper",
        name: "Paper Trading",
        icon: Activity,
        description:
          "Simulate trading on incoming market data and monitor positions.",
      },
    ],
  },
  {
    group: "System",
    items: [
      { path: "/settings", name: "Settings", icon: Settings },
      { path: "/control-panel", name: "Control Panel", icon: SlidersHorizontal },
    ],
  },
];
export const titles: Record<string, string> = {
  ...Object.fromEntries(
    destinations.flatMap((g) => g.items.map((item) => [item.path, item.name])),
  ),
  [system]: "System & Services",
  [logs]: "Logs & Diagnostics",
  "/account": "Account",
  "/portfolio": "Portfolio",
  "/replay": "Historical Replay",
};
type Mode = "expanded" | "compact" | "hidden";
function automatic(): Mode {
  return window.innerWidth < 680
    ? "hidden"
    : window.innerWidth < 1120
      ? "compact"
      : "expanded";
}
export const Navigation = createContext<{
  mode: Mode;
  narrow: boolean;
  setMode: (mode: Mode) => void;
}>({ mode: automatic(), narrow: automatic() === "hidden", setMode: () => {} });
export function useNavigationMode() {
  const [size, resize] = useState(automatic);
  const [choice, choose] = useState<{ size: Mode; mode: Mode }>();
  useEffect(() => {
    const measure = () => resize(automatic());
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, []);
  return {
    narrow: size === "hidden",
    mode: choice?.size === size ? choice.mode : size,
    setMode: (mode: Mode) => choose({ size, mode }),
  };
}
