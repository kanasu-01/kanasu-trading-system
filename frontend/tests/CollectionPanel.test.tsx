import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CollectionPanel } from "@/components/CollectionPanel";
import type { Book } from "@/pages/MarketPage";

afterEach(() => vi.unstubAllGlobals());
function setup() {
  const actions: string[] = [];
  let state = "disabled",
    version = 0;
  const watchCalls: string[][] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, options: RequestInit) => {
      if (path.endsWith("/live")) {
        const { instruments } = JSON.parse(String(options.body));
        watchCalls.push(instruments);
        return Response.json({
          authentication: "Authenticated",
          connected: true,
          capacity: 2,
          errors: {},
          rows: instruments.map((instrument: string) => ({
            instrument,
            state: "Stale",
            uses: ["Market Data"],
            phase: "Regular",
            latest: { price: 105, exchange_time: "2026-01-05T10:00:00+05:30" },
          })),
        });
      }
      if (options.method === "POST") {
        const { action, plan, token } = JSON.parse(String(options.body));
        actions.push(action);
        if (action === "preview") {
          expect(plan.intervals).toEqual(["1m", "1d"]);
          return Response.json({
            token: "review",
            requests: 2,
            estimate: 1024,
            available: 900000000,
            results: [],
            selected: ["ABC"],
            warnings: [],
            contracts: {},
          });
        }
        if (action === "enable") {
          expect(token).toEqual("review");
          state = "enabled";
        }
        if (action === "suspend") state = "suspended";
        version++;
      }
      return Response.json({ state, version, checks: [], runs: [] });
    }),
  );
  const book = {
    items: [{ id: "ABC", symbol: "ABC", name: "Example", exchange: "NSE" }],
  } as Book;
  const mark = vi.fn();
  const mounted = render(
    <CollectionPanel book={book} groups={[]} mark={mark} ref={null} />,
  );
  return { actions, watchCalls, mark, ...mounted };
}
it("requires a reviewed selection and preserves separate suspension", async () => {
  const { actions, mark } = setup();
  fireEvent.click(screen.getByText("Automatic Collection"));
  fireEvent.change(await screen.findByLabelText("Add listing"), {
    target: { value: "ABC" },
  });
  expect(mark).toHaveBeenCalledWith(true);
  fireEvent.click(screen.getByText("Preview collection"));
  await screen.findByText("Save and enable");
  expect(actions).toEqual(["preview"]);
  fireEvent.change(screen.getByLabelText("Minutes after close"), {
    target: { value: "5" },
  });
  expect(screen.queryByText("Save and enable")).toBeNull();
  fireEvent.click(screen.getByText("Preview collection"));
  fireEvent.click(await screen.findByText("Save and enable"));
  fireEvent.click(await screen.findByText("Suspend"));
  await screen.findByText("Resume schedule");
  expect(actions).toEqual(["preview", "preview", "enable", "suspend"]);
});
it("labels stale prices and releases view subscriptions", async () => {
  const { watchCalls, actions, unmount } = setup();
  fireEvent.click(screen.getByText("Live Data · Indian Markets"));
  fireEvent.change(await screen.findByLabelText("Watch instrument"), {
    target: { value: "ABC" },
  });
  await screen.findByText(/ABC · Stale/);
  expect(screen.getByText("105", { selector: "strong" })).toBeDefined();
  unmount();
  await waitFor(() => expect(watchCalls.at(-1)).toEqual([]));
  expect(actions).toEqual([]);
});
