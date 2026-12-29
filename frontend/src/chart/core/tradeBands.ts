// The full-height background behind the candles of each trade.
import {
  customSeriesDefaultOptions,
  type CustomData,
  type CustomSeriesOptions,
  type ICustomSeriesPaneRenderer,
  type ICustomSeriesPaneView,
  type PaneRendererCustomData,
  type Time,
} from "lightweight-charts";

export type Band = CustomData<Time> & { color: string };

/** One unbroken band: neighbouring candles share an edge, so no stripes show. */
export class TradeBands implements ICustomSeriesPaneView<Time, Band> {
  private data: PaneRendererCustomData<Time, Band> | null = null;

  private readonly painter: ICustomSeriesPaneRenderer = {
    draw: (target) =>
      target.useBitmapCoordinateSpace(
        ({ context, bitmapSize, horizontalPixelRatio }) => {
          const data = this.data;
          if (!data?.visibleRange) return;
          const half = data.barSpacing / 2;
          const pixel = (x: number) => Math.round(x * horizontalPixelRatio);
          let edge = 0;
          let after = NaN;
          const { from, to } = data.visibleRange;
          for (let i = from; i < to; i += 1) {
            const bar = data.bars[i];
            const left = bar.time === after ? edge : pixel(bar.x - half);
            edge = pixel(bar.x + half);
            after = bar.time + 1;
            // The library takes a point's colour out of the data it was given.
            context.fillStyle = bar.barColor;
            context.fillRect(left, 0, edge - left, bitmapSize.height);
          }
        },
      ),
  };

  renderer() {
    return this.painter;
  }

  update(data: PaneRendererCustomData<Time, Band>) {
    this.data = data;
  }

  priceValueBuilder() {
    return [0, 1];
  }

  isWhitespace(data: Band | { time: Time }): data is { time: Time } {
    return !("color" in data);
  }

  defaultOptions(): CustomSeriesOptions {
    return { ...customSeriesDefaultOptions };
  }
}
