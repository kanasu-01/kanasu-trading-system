import { useContext } from "react";
import { SessionContext } from "@/auth/session";
import { IndianMarkets } from "@/components/ChartViews";
import { Link } from "react-router-dom";
import { ArrowUpRight } from "lucide-react";
import { AppLayout } from "@/app/AppLayout";
import { destinations } from "@/app/navigation";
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
        {useContext(SessionContext)?.owner && <IndianMarkets />}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3 mt-9">
          {destinations
            .flatMap((group) => group.items)
            .map(
              (item) =>
                "description" in item && (
                  <Link key={item.path} to={item.path}>
                    <div className="flex items-center justify-between">
                      <item.icon aria-hidden />
                      <ArrowUpRight size={18} aria-hidden />
                    </div>
                    <h2>{item.name}</h2>
                    <p>{item.description}</p>
                  </Link>
                ),
            )}
        </div>
      </main>
    </AppLayout>
  );
}
