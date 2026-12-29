import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { SetupChart } from "@/api/paperViewApi";
import { TradeChart } from "@/chart/TradeChart";
import { TradeBands } from "@/chart/core/tradeBands";

const made = vi.hoisted(() => {
  const series: {
    type: string;
    pane: number;
    options: Record<string, unknown>;
    data: { time: number; value?: number; color?: string }[];
    removed: boolean;
  }[] = [];
  const markers = vi.fn();
  const scrolled: (
    range: { from: number; to: number } | null,
  ) => void = () => {};
  return { series, markers, scrolled };
});

vi.mock("lightweight-charts", () => ({
  AreaSeries: "Area",
  CandlestickSeries: "Candlestick",
  HistogramSeries: "Histogram",
  LineSeries: "Line",
  LineStyle: { Dashed: 2 },
  TickMarkType: { Time: 3 },
  createSeriesMarkers: () => ({ setMarkers: made.markers }),
  createChart: () => ({
    applyOptions: () => {},
    subscribeCrosshairMove: () => {},
    timeScale: () => ({
      subscribeVisibleLogicalRangeChange: (heard: typeof made.scrolled) =>
        (made.scrolled = heard),
    }),
    remove: () => {},
    panes: () => [],
    addSeries: (type: string, options = {}, pane = 0) => {
      const series = {
        type,
        pane,
        options: { ...options },
        data: [] as { time: number; value?: number }[],
        removed: false,
      };
      made.series.push(series);
      return {
        made: series,
        setData: (data: typeof series.data) => (series.data = data),
        applyOptions: (next: object) => Object.assign(series.options, next),
      };
    },
    addCustomSeries: (_view: object, options = {}) => {
      const series = {
        type: "Bands",
        pane: 0,
        options: { ...options },
        data: [] as { time: number; color?: string }[],
        removed: false,
      };
      made.series.push(series);
      return {
        made: series,
        setData: (data: typeof series.data) => (series.data = data),
      };
    },
    removeSeries: (series: { made: { removed: boolean } }) =>
      (series.made.removed = true),
  }),
}));

const candle = (minute: number, close: number, more = {}) => ({
  start: `2026-01-06T09:${minute}:00+05:30`,
  end: `2026-01-06T09:${minute + 5}:00+05:30`,
  open: close,
  high: close,
  low: close,
  close,
  volume: 1000,
  forming: false,
  stop: null,
  target: null,
  ...more,
});

const data: SetupChart = {
  setup: "one",
  message: "",
  candles: [
    candle(15, 99),
    candle(20, 101, { stop: 97, target: 110 }),
    candle(25, 104, { stop: 97, target: 110, forming: true }),
  ],
  lines: [
    { name: "SMA 9", pane: "price", values: [null, 100, 101] },
    { name: "RSI 14", pane: "RSI", values: [55, 60, 70] },
  ],
  trades: [
    {
      id: "t1",
      setup: "one",
      setup_name: "A",
      symbol: "ABC",
      quantity: 3,
      bought_at: "2026-01-06T09:21:00+05:30",
      buy_price: 100,
      sold_at: null,
      sell_price: null,
      profit: null,
    },
  ],
};

const drawn = () => made.series.filter((series) => !series.removed);

beforeEach(() => {
  made.series.length = 0;
  made.markers.mockReset();
});

describe("Paper Trading chart", () => {
  it("paints the trade background in its own colour as one unbroken band", () => {
    const painted: [string, number, number][] = [];
    const context = {
      fillStyle: "",
      fillRect(left: number, _top: number, width: number) {
        painted.push([this.fillStyle, left, left + width]);
      },
    };
    const bands = new TradeBands();
    bands.update({
      barSpacing: 7.3,
      visibleRange: { from: 0, to: 3 },
      // As the library hands them over: the colour is taken out of the data.
      bars: [0, 1, 2].map((time) => ({
        time,
        x: 10 + time * 7.3,
        barColor: "green",
        originalData: {},
      })),
    } as never);
    bands.renderer().draw(
      {
        useBitmapCoordinateSpace: (paint: (space: object) => void) =>
          paint({
            context,
            bitmapSize: { height: 100 },
            horizontalPixelRatio: 2,
          }),
      } as never,
      (() => null) as never,
      false,
    );
    expect(painted.map(([colour]) => colour)).toEqual([
      "green",
      "green",
      "green",
    ]);
    expect(painted[1][1]).toBe(painted[0][2]);
    expect(painted[2][1]).toBe(painted[1][2]);
  });

  it("asks for more candles when fewer than 50 are left to scroll back to", () => {
    const need = vi.fn();
    render(<TradeChart data={data} onNeedEarlier={need} />);
    made.scrolled(null);
    made.scrolled({ from: 50, to: 100 });
    expect(need).not.toHaveBeenCalled();
    made.scrolled({ from: 49.5, to: 99 });
    expect(need).toHaveBeenCalledTimes(1);
  });

  it("draws candles, arrows, the trade, stop, target and the rules' lines", () => {
    render(<TradeChart data={data} />);
    const [shade, candles, ...lines] = drawn();
    expect(candles.type).toBe("Candlestick");
    expect(candles.data).toHaveLength(3);
    // The open trade has a full-height green background while it is in profit.
    expect(shade.type).toBe("Bands");
    expect(shade.data.map((point) => point.color)).toEqual([
      expect.stringContaining("34,197,94"),
      expect.stringContaining("34,197,94"),
    ]);
    const values = lines.map((series) => series.data.map((p) => p.value));
    expect(values).toEqual([
      [100, 101],
      [55, 60, 70],
      [97, 97],
      [110, 110],
    ]);
    // The oscillator has a panel of its own below the prices.
    expect(lines.map((series) => series.pane)).toEqual([0, 1, 0, 0]);
    expect(made.markers).toHaveBeenLastCalledWith([
      // Under the lowest candle near it, so the label covers none.
      expect.objectContaining({
        shape: "arrowUp",
        price: 99,
        text: "BUY 3 @ 100",
      }),
    ]);
    const legend = screen.getByRole("list", { name: "Lines on the chart" });
    expect(within(legend).getByText(/RSI 14/)).toHaveTextContent("RSI panel");
    // The newest candle and its readings are written on the chart itself.
    expect(screen.getByText(/Forming/)).toHaveTextContent("C 104");
    expect(legend).toHaveTextContent("SMA 9 101");
    expect(legend).toHaveTextContent("Stop 97");
  });

  it("follows a sale and removes what no longer applies", () => {
    const { rerender } = render(<TradeChart data={data} />);
    rerender(
      <TradeChart
        data={{
          ...data,
          candles: data.candles.map((c) => ({
            ...c,
            stop: null,
            target: null,
          })),
          trades: [
            {
              ...data.trades[0],
              sold_at: "2026-01-06T09:26:00+05:30",
              sell_price: 97,
              profit: -9,
              reason: "Stop-loss",
            },
          ],
          rejected: [
            {
              at: "2026-01-06T09:16:00+05:30",
              side: "Buy",
              reason: "Order needs more money.",
            },
          ],
        }}
      />,
    );
    expect(drawn().map((series) => series.type)).toEqual([
      "Bands",
      "Candlestick",
      "Line",
      "Line",
    ]);
    // The candle it was bought in closed above the price; the sale lost.
    expect(drawn()[0].data.map((point) => point.color)).toEqual([
      expect.stringContaining("34,197,94"),
      expect.stringContaining("239,68,68"),
    ]);
    expect(made.markers.mock.lastCall![0]).toMatchObject([
      { shape: "square", text: "BUY rejected: Order needs more money." },
      { shape: "arrowUp" },
      { shape: "arrowDown", price: 104, text: "SELL 3 @ 97 · Stop-loss" },
    ]);
  });
});
