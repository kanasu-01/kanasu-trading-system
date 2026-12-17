import { act, render, screen, fireEvent, within } from "@testing-library/react";
import { vi, expect, it, afterEach } from "vitest";
import {
  MarketSearch,
  type Catalogue,
  type Listing,
} from "@/components/MarketSearch";
import { useMarket } from "@/components/useMarket";

const at = "2026-01-05T09:15:00+05:30";
const issue: Listing = {
  id: "1",
  name: "Stock",
  symbol: "RELIANCE",
  exchange: "NSE",
  segment: "EQ",
  kind: "Equity",
  status: "Active",
  start: at,
  end: at,
  known: at,
  underlying: null,
  side: null,
  strike: null,
  expiry: null,
  use: "Historical only",
  simulation: "Check at start",
};
function book(items: Listing[]): Catalogue {
  return {
    version: 1,
    verified: at,
    checked: at,
    at,
    source: "Fixture",
    items,
  };
}
afterEach(() => vi.unstubAllGlobals());

it("ranks exact matches before partial ones and preserves the selected id across filters", () => {
  const pick = vi.fn();
  const bse = { ...issue, exchange: "BSE", id: "B" };
  const derivative = {
    ...issue,
    id: "D",
    symbol: "A-RELIANCE-CALL",
    underlying: "N50",
    strike: "110.00",
    expiry: "2026-01-06",
    side: "Call",
    kind: "Option",
  };
  render(
    <MarketSearch
      book={book([derivative, issue, bse])}
      status={null}
      action={(r) => <button onClick={() => pick(r.id)}>Pick</button>}
    />,
  );
  const search = screen.getByRole("searchbox");
  fireEvent.change(search, { target: { value: "reLIance" } });
  expect(screen.getAllByRole("listitem")[0].textContent).toContain(
    "RELIANCE · NSE",
  );
  fireEvent.click(screen.getByText("Exchange and contract filters"));
  fireEvent.change(screen.getByLabelText("exchange"), {
    target: { value: "BSE" },
  });
  fireEvent.click(screen.getByText("Pick"));
  fireEvent.click(screen.getByText("Clear filters"));
  fireEvent.change(screen.getByLabelText("strike"), {
    target: { value: "110" },
  });
  fireEvent.change(screen.getByLabelText("Underlying identity"), {
    target: { value: "n50" },
  });
  fireEvent.change(screen.getByLabelText("expiry"), {
    target: { value: "2026-01-06" },
  });
  expect(
    within(screen.getByRole("listitem")).getByText(/A-RELIANCE-CALL/),
  ).toBeTruthy();
  fireEvent.change(screen.getByLabelText("side"), { target: { value: "Put" } });
  expect(screen.getByRole("status").textContent).toContain("No matches");
  expect(pick.mock.calls).toEqual([["B"]]);
});

function Delayed({ query }: { query: string }) {
  const { data, status } = useMarket<Catalogue>("/market?" + query);
  return <MarketSearch book={data} status={status} action={() => null} />;
}
it("discards late results without clearing typed search", async () => {
  const pending: ((response: Response) => void)[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise<Response>((resolve) => pending.push(resolve))),
  );
  const page = render(<Delayed query="old" />);
  expect(screen.getByText(/Searching/)).toBeTruthy();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "rel" } });
  page.rerender(<Delayed query="new" />);
  await act(async () => pending[1](Response.json(book([issue]))));
  await act(async () => pending[0](Response.json(book([]))));
  expect(screen.getByRole("listitem").textContent).toContain("NSE");
  expect(screen.getByDisplayValue("rel")).toBeTruthy();
});
