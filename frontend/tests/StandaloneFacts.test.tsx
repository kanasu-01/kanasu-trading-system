import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { StandaloneFacts } from "@/components/StandaloneFacts";

it("shows the before-fees basis, coverage warning, assumptions and open position", () => {
  render(
    <StandaloneFacts
      facts={{
        before_fees: true,
        coverage: {
          requested: { from: "2026-01-05", to: "2026-01-09" },
          gaps: [
            {
              period: "test",
              interval: "15m",
              start: "2026-01-06T09:15:00+05:30",
              end: "2026-01-06T09:30:00+05:30",
              reason: "Reason unknown",
            },
          ],
          excluded_sessions: [{ date: "2026-01-07", reason: "Holiday" }],
        },
        assumptions: ["Price step: ₹0.01 used where no verified tick applied."],
        open_position: {
          quantity: 10,
          entry_price: 1400,
          last_price: 1420,
          priced_at: "2026-01-09T15:15:00+05:30",
          unrealized_pnl: 200,
        },
      }}
    />,
  );
  expect(screen.getByRole("alert")).toHaveTextContent(
    /Incomplete candle coverage.*test · 15m.*Reason unknown/,
  );
  expect(screen.getByText("Profit before fees.")).toBeInTheDocument();
  expect(screen.getByText(/₹0.01 used/)).toBeInTheDocument();
  expect(screen.getByText(/Closed sessions skipped/)).toHaveTextContent("2026-01-07");
  expect(screen.getByText(/Open position, valued separately/)).toHaveTextContent(
    /10 bought at ₹1,400.00 · Last price ₹1,420.00/,
  );
});
