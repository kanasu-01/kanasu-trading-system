import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { HistoryPanel } from "@/components/HistoryPanel";

afterEach(() => vi.unstubAllGlobals());

function mount(withData = false) {
  const sent: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, options: RequestInit) => {
      if (options.method === "POST") sent.push(path);
      if (path.endsWith("/check"))
        return Response.json({
          results: [
            {
              instrument: "RELIANCE",
              interval: "15m",
              verified: 4,
              expected: 5,
              status: "Partial",
              bars: [],
              validation: "Verified",
              access: "Download missing periods",
            },
          ],
          tasks: [{ interval: "1m" }],
          token: "verified",
        });
      if (path.endsWith("/removal"))
        return Response.json({
          allowed: false,
          affected: [{ dependencies: ["saved evaluation"] }],
          consequence: "Protected",
        });
      if (path.endsWith("/history"))
        return Response.json({
          jobs: [],
          datasets: withData
            ? [
                {
                  instrument: "NSE-EQ-ABC",
                  interval: "1m",
                  basis: "raw",
                  source: "angelone",
                  revision: 1,
                  count: 1,
                  bytes: 144,
                },
              ]
            : [],
          storage: { available: 100000000, used: 1000 },
          policy: "LOCAL_FIRST",
        });
      if (path.includes("historical=true"))
        return Response.json({ items: [], records: [] });
      return Response.json({});
    }),
  );
  render(
    <MemoryRouter
      initialEntries={[
        {
          pathname: "/market",
          state: {
            historyRequest: {
              instrument: "NSE-EQ-RELIANCE",
              symbol: "RELIANCE",
              interval: "15m",
              start: "2026-01-05T09:15",
              end: "2026-01-05T10:30",
            },
          },
        },
      ]}
    >
      <HistoryPanel />
    </MemoryRouter>,
  );
  return sent;
}

it("prefills a Backtest request and waits for authorization", async () => {
  const sent = mount();
  await screen.findByText(/LOCAL_FIRST/);
  expect(screen.getByDisplayValue("2026-01-05T09:15")).toBeTruthy();
  expect(sent).toEqual([]);
  fireEvent.click(screen.getByText("Check coverage"));
  await screen.findByText(/4 of 5 observations/);
  expect(sent).toEqual(["/api/market/history/check"]);
  fireEvent.click(screen.getByText("Authorize and start acquisition"));
  await waitFor(() =>
    expect(sent[1]).toMatch(/history\/start\?key=.*token=verified/),
  );
  expect(await screen.findByText(/Acquisition queued/)).toBeTruthy();
});

it("invalidates a proposal after any change to reviewed inputs", async () => {
  const sent = mount();
  await screen.findByText(/LOCAL_FIRST/);
  fireEvent.click(screen.getByText("Check coverage"));
  await screen.findByText(/4 of 5 observations/);
  fireEvent.change(screen.getByLabelText("Original source"), {
    target: { value: "archive" },
  });
  expect(screen.queryByText("Authorize and start acquisition")).toBeNull();
  expect(sent).toHaveLength(1);
});

it("shows protected inputs without enabling a destructive action", async () => {
  const sent = mount(true);
  fireEvent.click(await screen.findByLabelText(/for deletion review/));
  fireEvent.click(screen.getByText(/Delete original history/));
  fireEvent.click(screen.getByText("Review permanent deletion"));
  expect(await screen.findByText(/Protected by active/)).toBeTruthy();
  expect(screen.queryByText("Permanently delete reviewed history")).toBeNull();
  fireEvent.click(screen.getByText("Cancel deletion"));
  expect(sent).toEqual(["/api/market/history/removal"]);
});
