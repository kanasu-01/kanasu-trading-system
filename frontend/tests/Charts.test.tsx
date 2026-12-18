import { it, expect, vi, afterEach } from "vitest";
import {
  render,
  screen,
  fireEvent,
  waitFor,
  act,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { useState } from "react";
import { geometry } from "@/chart/geometry";
import {
  summary,
  withEvidence,
  standard,
  catalogue,
  kinds,
  type Study,
  type Point,
  type Preferences,
} from "@/chart/model";
import type { BarRecord, ConfirmedExecution } from "@/types/BarRecord";
import { Controls } from "@/chart/Controls";
import { IndianMarkets } from "@/components/CandleChart";
import { useProjection } from "@/chart/useProjection";

const at = (n: number) =>
  new Date(Date.parse("2026-01-05T09:15:00+05:30") + 60000 * n).toISOString();
const bar = (n: number): Point => ({
  start: at(n),
  end: at(n + 1),
  open: 100,
  high: 108,
  low: 97,
  close: 104,
  volume: 12,
  interest: 1200 + n * 60,
  state: "Complete",
  values: [],
  kind: "Recorded",
});
const data = [bar(0), bar(1), bar(2)];
const fill = (n: number, change: Partial<ConfirmedExecution> = {}) =>
  ({
    symbol: "ABC",
    timestamp: at(n),
    event: "BUY",
    price: 100,
    quantity: 10,
    net_pnl: null,
    ...change,
  }) as ConfirmedExecution;
function record(
  n: number,
  executions: ConfirmedExecution[] = [],
  signal?: string,
) {
  return {
    ...bar(n),
    timestamp: at(n),
    signal,
    executions,
    decision_snapshot: { fast_sma: 98 },
  } as unknown as BarRecord;
}
const study = (name: string): Study => ({
  name,
  params: catalogue[name][1],
  source: "close",
  color: "#9944aa",
  visible: true,
});
afterEach(() => {
  vi.unstubAllGlobals();
});
it.each(kinds)("projects %s using identical prices, isolating gaps", (kind) => {
  const rows = data.map((r, i) => ({ ...r, breakBefore: i === 2 }));
  const { lines } = geometry(rows, { ...standard(), kind }, "", true);
  expect(lines.map((l) => l.points.length)).toEqual([2, 1]);
  expect(lines[0].points[0].value).toBe(104);
  if (kind === "Candlestick" || kind === "Bar")
    expect(lines[0].points[0]).toMatchObject({
      open: 100,
      high: 108,
      low: 97,
      close: 104,
    });
});
it("keeps volume averages together and unrelated units off the price axis", () => {
  const studies = Object.keys(catalogue).map(study);
  expect(studies.length).toBe(12);
  const rows = data.map((r) => ({
    ...r,
    values: studies.map(() => [1, 2, 3]),
  }));
  const { lines, panes } = geometry(
    rows,
    { ...standard(), studies, oi: true },
    "",
    false,
  );
  expect(panes).toBe(9);
  expect(lines.filter((l) => l.pane === 1).map((l) => l.kind)).toEqual([
    "Histogram",
    "Line",
  ]);
  expect(lines.filter((l) => l.pane === 0)).toHaveLength(8);
  expect(lines.filter((l) => l.pane === 2)).toHaveLength(1);
});
it("calculates single candle, selected period and missing coverage from the right endpoints", () => {
  expect(summary(data, 1, 1)).toMatchObject({
    range: 11,
    delta: 4,
    percent: 4,
    oiChange: 60,
    volume: 12,
  });
  expect(summary(data, 0, 2)).toMatchObject({ oiChange: null, volume: 36 });
  expect(
    summary(
      [
        { ...bar(0), interest: 0 },
        { ...bar(1), volume: 0, interest: 0 },
      ],
      1,
      1,
    ),
  ).toMatchObject({ oiChange: 0, volume: 0 });
  expect(
    summary([bar(0), { ...bar(1), breakBefore: true }, bar(2)], 0, 2),
  ).toMatchObject({ incomplete: true, volume: null, oiChange: null });
  expect(
    summary(
      [
        { ...bar(0), interest: null },
        { ...bar(1), volume: null, state: "Forming" },
      ],
      1,
      1,
    ),
  ).toMatchObject({ oiChange: null, volume: null, provisional: true });
});
it("respects recorded fills, level timing, grouped events, instrument and rewind", () => {
  const records = [
    record(0, [], "BUY"),
    record(1, [fill(1)]),
    record(2, [fill(2, { event: "STOP_EXIT", price: 102, net_pnl: -2 })]),
  ];
  records[1].decision_snapshot.stop_price = 95;
  const prefix = withEvidence(data.slice(0, 2), records.slice(0, 2));
  const early = geometry(prefix, standard(), "ABC", true);
  expect(early.markers.map((m) => m.text)).toEqual([
    "BUY signal",
    "Long entry 100",
  ]);
  expect(early.lines.some((l) => l.zone)).toBe(false);
  expect(early.lines.some((l) => l.points[0].value === 95)).toBe(true);
  const full = withEvidence(data, records);
  expect(
    geometry(full, standard(), "ABC", true).lines.find((l) => l.zone)?.color,
  ).toBe("#ef444433");
  expect(geometry(full, standard(), "INDEX", true).markers).toHaveLength(1);
  const one = withEvidence([{ ...bar(0), end: at(3) }], records);
  const merged = geometry(one, standard(), "ABC", false);
  expect(merged.markers).toHaveLength(3);
  expect(merged.lines.some((l) => l.zone)).toBe(false);
  expect(
    geometry(
      full,
      { ...standard(), markers: false, zones: false, signals: false },
      "ABC",
      false,
    ).markers,
  ).toEqual([]);
  expect(records[2].executions[0].price).toBe(102);
});
it("preserves separate short and partial events without using price direction as an outcome", () => {
  const rows = withEvidence(data, [
    record(0, [fill(0, { action: "Short entry", event: "SELL" })]),
    record(1, [fill(1, { action: "Exit", quantity: 4, net_pnl: 1 })]),
    record(2, [fill(2, { action: "Exit", quantity: 6, net_pnl: 5 })]),
  ]);
  expect(
    geometry(rows.slice(0, 2), standard(), "ABC", false).lines.some(
      (l) => l.zone,
    ),
  ).toBe(false);
  const { lines, markers } = geometry(rows, standard(), "ABC", false);
  expect(markers.map((m) => m.text)).toEqual([
    "Short entry 100",
    "Exit 100",
    "Exit 100",
  ]);
  expect(lines.filter((l) => l.zone)).toHaveLength(1);
});
it("applies only indicator settings, renames, updates and confirms destructive actions", () => {
  const initial: Preferences = {
    instrument: "ABC",
    views: { Market: { ...standard("1d"), oi: true } },
    templates: { Trend: [study("EMA")] },
  };
  const changed = vi.fn<(prefs: Preferences) => void>();
  const latest = () => changed.mock.lastCall![0];
  function Mount() {
    const [prefs, set] = useState(initial);
    function save(next: Preferences) {
      changed(next);
      set(next);
    }
    const style = prefs.views.Market!;
    return (
      <Controls
        mode="Market"
        style={style}
        initial={standard()}
        adjust={(s) =>
          save({ ...prefs, views: { Market: { ...style, ...s } } })
        }
        prefs={prefs}
        save={save}
        recorded={false}
      />
    );
  }
  render(<Mount />);
  const click = (s: string) => fireEvent.click(screen.getByText(s));
  click("Apply template");
  expect(latest().views.Market).toMatchObject({
    interval: "1d",
    oi: true,
    studies: [study("EMA")],
  });
  click("Add EMA");
  click("Update from chart");
  expect(latest().templates.Trend).toHaveLength(2);
  fireEvent.change(screen.getByLabelText("Template name"), {
    target: { value: "New" },
  });
  click("Rename to entered name");
  expect(latest().templates.New).toHaveLength(2);
  vi.stubGlobal(
    "confirm",
    vi.fn().mockReturnValueOnce(false).mockReturnValue(true),
  );
  click("Delete template");
  expect(latest().templates.New).toBeDefined();
  click("Reset preferences");
  expect(latest().views.Market).toEqual(standard());
  expect(latest().templates.New).toBeDefined();
  click("Delete template");
  expect(latest().templates).toEqual({});
  expect(latest().instrument).toBe("ABC");
});
it("ignores late answers from a different listing and aborts on close", async () => {
  let finish!: (r: Response) => void;
  const fetch = vi
    .fn()
    .mockImplementationOnce(
      () =>
        new Promise<Response>((r) => {
          finish = r;
        }),
    )
    .mockResolvedValueOnce(Response.json({ rows: [bar(2)] }));
  vi.stubGlobal("fetch", fetch);
  function View({ id }: { id: string }) {
    const x = useProjection({ instrument: id });
    return <p>{x.data?.rows[0].start}</p>;
  }
  const { rerender, unmount } = render(<View id="A" />);
  rerender(<View id="B" />);
  await screen.findByText(at(2));
  await act(async () => finish(Response.json({ rows: [bar(1)] })));
  expect(screen.queryByText(at(1))).toBeNull();
  unmount();
  expect(fetch.mock.calls[1][1].signal.aborted).toBe(true);
});
it("retains authorized indices independently when one is unavailable and releases each lease", async () => {
  const items = [
    {
      name: "NIFTY 50",
      symbol: "NIFTY",
      exchange: "NSE",
      id: "one",
      kind: "Index",
    },
    {
      name: "SENSEX",
      symbol: "SENSEX",
      exchange: "BSE",
      id: "two",
      kind: "Index",
    },
  ];
  const fetch = vi.fn(async (path: string, init: RequestInit) => {
    if (path === "/api/market") return Response.json({ items });
    if (path === "/api/market/live") return Response.json({});
    const q = JSON.parse(String(init.body));
    if (q.instrument === "one")
      return Response.json(
        { code: "missing", message: "Unavailable" },
        { status: 409 },
      );
    return Response.json({
      rows: [],
      detail: {
        phase: "Regular",
        freshness: "Delayed",
        quote: { price: 345, exchange_time: at(1), change: 1, percent: 0.3 },
      },
    });
  });
  vi.stubGlobal("fetch", fetch);
  const { unmount } = render(
    <MemoryRouter>
      <IndianMarkets />
    </MemoryRouter>,
  );
  await waitFor(() => expect(screen.getByText(/345 points/)).toBeVisible());
  expect(screen.getByText(/Delayed/)).toBeVisible();
  expect(screen.getByText(/NIFTY BANK/)).toBeVisible();
  unmount();
  expect(
    fetch.mock.calls.filter((c) => c[0] === "/api/market/live"),
  ).toHaveLength(2);
});
it("keeps an unresolved gap visible on every price view and suppresses missing endpoint comparisons", () => {
  const rows = [bar(0), { ...bar(2), breakBefore: true }];
  for (const kind of kinds) {
    const view = geometry(
      rows,
      { ...standard(), kind, markers: false },
      "ABC",
      true,
    );
    expect(view.priceSegments).toBe(2);
    expect(view.markers).toMatchObject([
      { text: "Time gap", time: Date.parse(at(2)) / 1000 },
    ]);
  }
  expect(
    summary([bar(0), { ...bar(1), state: "Incomplete" }], 0, 1),
  ).toMatchObject({
    incomplete: true,
    delta: null,
    percent: null,
    oiChange: null,
    volume: null,
  });
  expect(summary([{ ...bar(0), previousInterest: 1160 }], 0, 0).oiChange).toBe(
    40,
  );
});
