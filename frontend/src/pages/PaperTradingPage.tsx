import {
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Link, useSearchParams } from "react-router-dom";

import { ApiRequestError } from "@/api/apiClient";
import {
  paperApi,
  practiceApi,
  type PaperSetup,
  type PaperView,
  type PracticeCommand,
  type SetupChart,
} from "@/api/paperViewApi";
import { AppLayout } from "@/app/AppLayout";
import { SectionButton } from "@/backtest/SectionButton";
import "@/backtest/backtest.css";
import { TradeChart } from "@/components/ChartViews";
import { DashboardSection } from "@/components/dashboard/DashboardSection";
import { MetricCard } from "@/components/dashboard/MetricCard";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { logs, System } from "@/diagnostics/system";
import { gain, marketTime, money } from "@/lib/display";

const POLL_INTERVAL_MS = 2000;
const PRACTICE_POLL_MS = 1000;
const LIVE_CHART_MS = 1000; // the forming candle moves every second
const PRACTICE_CHART_MS = 400;
const CANDLE_MS = 600; // one candle at speed 1, as in Historical Replay

const sections = [
  { id: "controls", name: "Controls" },
  { id: "overview", name: "Overview" },
  { id: "chart", name: "Price Chart" },
  { id: "orders", name: "Orders" },
  { id: "trades", name: "Trades" },
  { id: "daily", name: "Daily List" },
  { id: "assumptions", name: "Assumptions" },
] as const;

type Section = (typeof sections)[number]["id"];

// The sections above are real Paper Trading. Practice is one screen of its own.
const menu = [...sections, { id: "practice", name: "Practice" }] as const;

function message(error: unknown) {
  return error instanceof ApiRequestError || error instanceof Error
    ? error.message
    : "Paper Trading is unavailable.";
}

function Switch({
  label,
  checked,
  disabled,
  change,
}: {
  label: string;
  checked: boolean;
  disabled: boolean;
  change: (on: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-2">
      <input
        type="checkbox"
        role="switch"
        checked={checked}
        disabled={disabled}
        aria-label={label}
        onChange={(event) => change(event.target.checked)}
      />
      <span>{checked ? "On" : "Off"}</span>
    </label>
  );
}

function StartMoney({
  disabled,
  set,
}: {
  disabled: boolean;
  set: (amount: number) => void;
}) {
  const [text, type] = useState("");
  const amount = Number(text);
  return (
    <form
      className="mb-6 flex flex-wrap items-end gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (
          amount > 0 &&
          window.confirm(
            `Set the starting virtual money to ${money(amount)}? It can be set only once.`,
          )
        )
          set(amount);
      }}
    >
      <label className="flex flex-col gap-1">
        Starting virtual money (₹)
        <input
          type="number"
          min="1"
          step="any"
          inputMode="decimal"
          value={text}
          onChange={(event) => type(event.target.value)}
        />
      </label>
      <Button type="submit" disabled={disabled || !(amount > 0)}>
        Set starting money
      </Button>
    </form>
  );
}

function Account({ view }: { view: PaperView }) {
  const account = view.account;
  if (!account.opened) return null;
  const old = account.old ? " · uses an old price" : "";
  return (
    <DashboardSection title="Account · Simulated · Before fees">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <MetricCard label="Cash" value={money(account.cash)} />
        <MetricCard label="Unsettled money" value={money(account.unsettled)} />
        <MetricCard label="Money set aside" value={money(account.reserved)} />
        <MetricCard label="Available money" value={money(account.available)} />
        <MetricCard label={"Total value" + old} value={money(account.total)} />
        <MetricCard
          label={"Today's profit" + old}
          value={gain(account.today)}
        />
      </div>
    </DashboardSection>
  );
}

/** The most stocks a setup may hold at once. */
function StockLimit({
  setup,
  disabled,
  save,
}: {
  setup: PaperSetup;
  disabled: boolean;
  save: (stocks: number) => void;
}) {
  const [text, type] = useState<string>();
  const value = Number(text ?? setup.limit);
  return (
    <form
      className="flex items-center gap-2 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        type(undefined);
        save(value);
      }}
    >
      <label className="flex items-center gap-2">
        Most stocks held at once
        <input
          type="number"
          className="w-20"
          min="1"
          max="600"
          step="1"
          aria-label={`Most stocks held at once for ${setup.name}`}
          value={text ?? String(setup.limit)}
          onChange={(event) => type(event.target.value)}
        />
      </label>
      {text !== undefined && value !== setup.limit && (
        <Button
          type="submit"
          variant="outline"
          disabled={disabled || !(Number.isInteger(value) && value >= 1)}
        >
          Save limit
        </Button>
      )}
    </form>
  );
}

/** Each stock of a setup that has several. */
function Stocks({
  setup,
  chart,
}: {
  setup: PaperSetup;
  chart: (instrument: string) => void;
}) {
  return (
    <details>
      <summary className="text-sm">
        {setup.stocks!.length} stocks · holding {setup.held}
      </summary>
      <Table
        title={`Stocks of ${setup.name}`}
        empty="No stocks."
        heads={["Stock", "Status", "Last price", "Position", "Profit"]}
        rows={setup.stocks!.map((stock) => ({
          key: stock.key,
          cells: [
            <button
              type="button"
              className="underline"
              onClick={() => chart(stock.instrument)}
            >
              {stock.symbol}
            </button>,
            stock.status + (stock.reason ? ` · ${stock.reason}` : ""),
            money(stock.price) + (stock.price_old ? " · old" : ""),
            stock.position
              ? `${stock.position.quantity} at ${money(stock.position.entry_price)}`
              : "—",
            gain(stock.profit),
          ],
        }))}
      />
    </details>
  );
}

function Setup({
  setup,
  disabled,
  choose,
  sell,
}: {
  setup: PaperSetup;
  disabled: boolean;
  choose: () => void;
  sell: () => void;
}) {
  const held = setup.position;
  const holds = !!held || !!setup.held;
  return (
    <Card role="group" aria-label={setup.name}>
      <CardContent className="space-y-2 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <strong>{setup.name}</strong>
          <span>{setup.on ? "On" : "Off"}</span>
        </div>
        <p className="text-sm">
          {setup.symbol} · {setup.candle} candles ·{" "}
          {setup.intraday ? "Intraday" : "Overnight"}
          {setup.strategy_name && ` · ${setup.strategy_name}`}
          {!setup.stoploss && (
            <strong className="text-amber-300"> · No stop-loss</strong>
          )}
        </p>
        <p>
          <strong>{setup.status}</strong>
          {setup.reason && ` · ${setup.reason}`}
        </p>
        <p className="text-sm">
          {setup.stocks ? (
            `Holding ${setup.held} of at most ${setup.limit} stocks · ` +
            `${setup.stocks.length} watched`
          ) : (
            <>
              Last price {money(setup.price)}
              {setup.price_at && ` at ${marketTime(setup.price_at)}`}
              {setup.price_old && " · Old price"}
            </>
          )}
        </p>
        {held && (
          <p className="text-sm">
            Holding {held.quantity} bought at {money(held.entry_price)} · Stop{" "}
            {held.stop === null ? "none" : money(held.stop)} · Target{" "}
            {held.target === null ? "none" : money(held.target)}
          </p>
        )}
        <p className="text-sm">
          Own profit {gain(setup.profit)}
          {holds && setup.price_old && " · uses an old price"}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={choose}>
            Show chart
          </Button>
          {holds && (
            <Button
              variant="destructive"
              disabled={disabled || setup.selling}
              onClick={sell}
            >
              {setup.selling ? "Selling…" : "Sell now"}
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

function Table({
  title,
  heads,
  rows,
  empty,
}: {
  title: string;
  heads: string[];
  rows: { key: string; cells: ReactNode[] }[];
  empty: string;
}) {
  return (
    <DashboardSection title={title}>
      {rows.length ? (
        <div className="records max-h-96 overflow-auto" tabIndex={0}>
          <table aria-label={title}>
            <thead>
              <tr>
                {heads.map((head) => (
                  <th key={head} scope="col">
                    {head}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key}>
                  {row.cells.map((cell, index) => (
                    <td key={heads[index]}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>{empty}</p>
      )}
    </DashboardSection>
  );
}

function Orders({ view }: { view: PaperView }) {
  return (
    <Table
      title="Orders"
      empty="No Paper orders yet."
      heads={[
        "Time",
        "Setup",
        "Order",
        "Quantity",
        "Price",
        "Status",
        "Reason",
      ]}
      rows={view.orders.map((order) => ({
        key: order.order,
        cells: [
          marketTime(order.at),
          `${order.setup_name} (${order.symbol})`,
          `${order.side} · ${order.purpose} · ${order.kind}`,
          order.quantity || "—",
          money(order.price ?? order.limit ?? order.trigger),
          order.status,
          order.reason,
        ],
      }))}
    />
  );
}

function Trades({ view, title }: { view: PaperView; title: string }) {
  return (
    <Table
      title={title}
      empty="No trades yet."
      heads={[
        "Setup",
        "Quantity",
        "Bought",
        "Buy price",
        "Sold",
        "Sell price",
        "Sold because",
        "Profit",
      ]}
      rows={view.trades.map((trade) => ({
        key: trade.id,
        cells: [
          `${trade.setup_name} (${trade.symbol})`,
          trade.quantity,
          marketTime(trade.bought_at),
          money(trade.buy_price),
          trade.sold_at ? marketTime(trade.sold_at) : "Open",
          money(trade.sell_price),
          trade.reason ?? "—",
          trade.profit === null ? "Open" : gain(trade.profit),
        ],
      }))}
    />
  );
}

function Box({
  label,
  value,
  note,
  amount,
}: {
  label: string;
  value: string | number;
  note?: string;
  /** Colours the value: green for a gain, red for a loss. */
  amount?: number;
}) {
  const tone = !amount ? "" : amount > 0 ? " text-green-500" : " text-red-500";
  return (
    <Card className="gap-0 py-0">
      <CardContent className="px-3 py-1.5">
        <div className="truncate text-xs text-slate-400">{label}</div>
        <div className={"truncate text-base font-semibold leading-5" + tone}>
          {value}
        </div>
        <div className="truncate text-xs text-slate-400" title={note}>
          {note || "\u00a0"}
        </div>
      </CardContent>
    </Card>
  );
}

const boxes = "grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6";

/** Two rows of boxes, then today's trades and every setup. */
function ChartOverview({
  view,
  setup,
  open,
}: {
  view: PaperView;
  setup: PaperSetup;
  open: (id: string) => void;
}) {
  const held = setup.position;
  const account = view.account.opened ? view.account : null;
  const today = view.now.slice(0, 10);
  const closed = view.trades.filter((trade) =>
    trade.sold_at?.startsWith(today),
  );
  const running = view.on ? view.setups.filter((row) => row.on).length : 0;
  const total = account ? account.total - account.starting : 0;
  const fees = (old?: boolean) =>
    old ? "Before fees · Uses an old price" : "Before fees";
  const trades = view.trades.filter(
    (trade) =>
      trade.setup === (setup.key ?? setup.id) &&
      (!trade.sold_at || trade.sold_at.startsWith(today)),
  );
  return (
    <>
      <div role="group" aria-label="All strategies" className={"mt-2 " + boxes}>
        <Box label="Strategies running" value={running} />
        <Box
          label="Open trades"
          value={view.setups.reduce(
            (count, row) => count + (row.held ?? (row.position ? 1 : 0)),
            0,
          )}
        />
        <Box
          label="Profit trades today"
          value={closed.filter((trade) => (trade.profit ?? 0) > 0).length}
        />
        <Box
          label="Loss trades today"
          value={closed.filter((trade) => (trade.profit ?? 0) < 0).length}
        />
        <Box
          label="Today's P&L"
          value={account ? gain(account.today) : "—"}
          amount={account?.today}
          note={fees(account?.old)}
        />
        <Box
          label="Total P&L"
          value={account ? gain(total) : "—"}
          amount={total}
          note={fees(account?.old)}
        />
      </div>
      <div
        role="group"
        aria-label="This strategy"
        className={"mb-6 mt-2 " + boxes}
      >
        <Box label="This strategy" value={setup.status} note={setup.reason} />
        <Box
          label="Position"
          value={
            held
              ? `${held.quantity} at ${money(held.entry_price)}`
              : "No position"
          }
        />
        <Box label="Stop" value={held?.stop == null ? "—" : money(held.stop)} />
        <Box
          label="Target"
          value={held?.target == null ? "—" : money(held.target)}
        />
        <Box
          label="Strategy P&L"
          value={gain(setup.profit)}
          amount={setup.profit}
          note={fees(!!held && setup.price_old)}
        />
        <Box
          label="Account value"
          value={account ? money(account.total) : "—"}
          note={account ? `Available ${money(account.available)}` : ""}
        />
      </div>
      <Trades view={{ ...view, trades }} title="Today's trades" />
      <Table
        title="All setups"
        empty="No setups yet."
        heads={["Setup", "State", "Profit"]}
        rows={view.setups.map((row) => ({
          key: row.id,
          cells: [
            <button
              type="button"
              className="underline"
              aria-current={row.id === setup.id ? "true" : undefined}
              onClick={() => open(row.id)}
            >
              {row.name}
            </button>,
            row.status === "Off"
              ? "Off"
              : `${row.on ? "On" : "Off"} · ${row.status}`,
            gain(row.profit),
          ],
        }))}
      />
    </>
  );
}

function DailyList({ view }: { view: PaperView }) {
  return (
    <DashboardSection title="Daily list">
      {view.days.length === 0 && <p>Nothing recorded yet.</p>}
      {view.days.map((day, index) => (
        <details key={day.day} open={index === 0}>
          <summary>{day.day}</summary>
          <ul className="space-y-1 text-sm">
            {day.items.map((item, position) => (
              <li key={item.at + position}>
                {marketTime(item.at)} · {item.text}
              </li>
            ))}
          </ul>
        </details>
      ))}
    </DashboardSection>
  );
}

function useView(load: () => Promise<PaperView>, every: number) {
  const { stale } = useContext(System);
  const [view, show] = useState<PaperView | null>(null);
  const [refreshError, lost] = useState("");
  const [actionError, refuse] = useState("");
  const [busy, work] = useState(false);
  // A slower, earlier read must never replace the result of a later switch.
  const turn = useRef(0);

  useEffect(() => {
    let live = true;
    let timer = 0;
    async function poll() {
      const asked = turn.current;
      try {
        const latest = await load();
        if (live && asked === turn.current) {
          show(latest);
          lost("");
        }
      } catch (error) {
        if (live) lost(message(error));
      }
      if (live) timer = window.setTimeout(poll, every);
    }
    void poll();
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [load, every]);

  async function act(request: () => Promise<PaperView>) {
    turn.current += 1;
    work(true);
    refuse("");
    try {
      const latest = await request();
      turn.current += 1;
      show(latest);
      lost("");
    } catch (error) {
      refuse(message(error));
    } finally {
      work(false);
    }
  }

  return {
    view,
    refreshError,
    actionError,
    act,
    unsure: busy || stale || !!refreshError || !view,
  };
}

function Frame({
  title,
  current,
  choose,
  page,
  compact = false,
  beside,
  children,
}: {
  compact?: boolean;
  /** Shown next to the heading in place of the notes. */
  beside?: (view: PaperView) => ReactNode;
  title: string;
  current: Section | "practice";
  choose: (id: Section | "practice") => void;
  page: ReturnType<typeof useView>;
  children: (view: PaperView) => ReactNode;
}) {
  const { view, refreshError, actionError } = page;
  return (
    <AppLayout
      header={{
        end: (
          <SectionButton<Section | "practice">
            label="Paper sections"
            current={current}
            choose={choose}
            items={menu}
          />
        ),
      }}
    >
      <main className="workspace-page">
        <div
          className={
            beside
              ? "mb-2 flex flex-wrap items-center gap-x-4"
              : compact
                ? "mb-2 flex flex-wrap items-baseline gap-x-4"
                : "mb-6"
          }
        >
          <h1
            className={
              compact ? "text-xl font-bold" : "mb-1 text-3xl font-bold"
            }
          >
            {title}
          </h1>
          {beside ? (
            view && (
              <>
                {beside(view)}
                {!view.on && (
                  <p className="text-amber-300">Paper Trading is off.</p>
                )}
              </>
            )
          ) : (
            <>
              <p>Simulated · Before fees · No real order is placed.</p>
              {view && !view.practice && (
                <p>Paper Trading is {view.on ? "on" : "off"}.</p>
              )}
            </>
          )}
        </div>

        {!view && !refreshError && <p role="status">Loading Paper Trading…</p>}
        {refreshError && (
          <p role="alert" className="mb-4 text-red-400">
            {refreshError} {view && "What is shown may be old."}{" "}
            <Link to={logs}>Open Diagnostics</Link>
          </p>
        )}
        {actionError && (
          <p role="alert" className="mb-4 text-red-400">
            {actionError} <Link to={logs}>Open Diagnostics</Link>
          </p>
        )}

        {view && (
          <>
            {view.account.problem && (
              <p role="alert" className="mb-4 text-red-400">
                {view.account.problem} <Link to={logs}>Open Diagnostics</Link>
              </p>
            )}
            {children(view)}
          </>
        )}
      </main>
    </AppLayout>
  );
}

const noSetups = (
  <p>
    Save a named setup on a strategy first. Every named setup that Backtest can
    run appears here. <Link to="/backtest">Open Backtesting</Link>
  </p>
);

/** Reads one setup's chart again and again while it is on the screen. */
function useChart(
  load: (setup: string) => Promise<SetupChart>,
  setup: string,
  every: number,
  run = 0,
) {
  const key = `${setup} ${run}`;
  const [result, set] = useState<{
    key: string;
    data?: SetupChart;
    error?: string;
  }>();
  useEffect(() => {
    let live = true;
    let timer = 0;
    async function poll() {
      try {
        const data = await load(setup);
        if (live) set({ key, data });
      } catch (error) {
        const text =
          error instanceof ApiRequestError && error.status === 404
            ? "Restart Kanasu to see this chart."
            : message(error);
        if (live)
          set((old) => ({
            key,
            data: old?.key === key ? old.data : undefined,
            error: text,
          }));
      }
      if (live) timer = window.setTimeout(poll, every);
    }
    void poll();
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [load, setup, every, key]);
  return result?.key === key ? result : undefined;
}

function ChartNotice({ chart }: { chart?: ReturnType<typeof useChart> }) {
  if (!chart) return <p role="status">Loading the chart…</p>;
  return (
    <>
      {chart.error && (
        <p role="alert" className="mb-2 text-red-400">
          {chart.error} {chart.data && "What is shown may be old."}
        </p>
      )}
      {chart.data?.message && <p role="status">{chart.data.message}</p>}
    </>
  );
}

/**
 * How many earlier candles to ask for. Scrolling near the oldest one asks for 250
 * more, once the last request has been answered.
 */
function useEarlier(
  load: (setup: string, back?: number) => Promise<SetupChart>,
) {
  const [back, set] = useState(0);
  return {
    load: useCallback(
      (setup: string) => (back ? load(setup, back) : load(setup)),
      [load, back],
    ),
    more: (data: SetupChart) => {
      if (data.more && data.back === back) set(back + 250);
    },
  };
}

/** Real Paper Trading: the live chart. It cannot be paused or moved. */
function LiveChart({ setup, stock }: { setup: string; stock?: string }) {
  const earlier = useEarlier(
    useCallback(
      (id: string, back?: number) => {
        if (stock) return paperApi.chart(id, back, stock);
        return back ? paperApi.chart(id, back) : paperApi.chart(id);
      },
      [stock],
    ),
  );
  const chart = useChart(earlier.load, setup, LIVE_CHART_MS);
  return (
    <>
      <ChartNotice chart={chart} />
      {chart?.data && chart.data.candles.length > 0 && (
        <TradeChart
          // Leaves room for the two rows of boxes below.
          height="calc(100vh - 21rem)"
          data={chart.data}
          onNeedEarlier={() => earlier.more(chart.data!)}
        />
      )}
    </>
  );
}

/** The chart, trades and profit as they were when the candle at last ended. */
function asOf(data: SetupChart, last: number): SetupChart {
  const end = data.candles[last]?.end;
  const before = (at: string) => !!end && Date.parse(at) < Date.parse(end);
  return {
    ...data,
    candles: data.candles.slice(0, last + 1),
    lines: data.lines.map((line) => ({
      ...line,
      values: line.values.slice(0, last + 1),
    })),
    trades: data.trades
      .filter((trade) => trade.bought_at && before(trade.bought_at))
      .map((trade) =>
        !trade.sold_at || before(trade.sold_at)
          ? trade
          : {
              ...trade,
              sold_at: null,
              sell_price: null,
              profit: null,
              reason: null,
            },
      ),
    rejected: (data.rejected ?? []).filter((order) => before(order.at)),
  };
}

function profitOf(data: SetupChart) {
  const close = data.candles.at(-1)?.close ?? 0;
  return data.trades.reduce(
    (total, trade) =>
      total +
      (trade.profit ?? (close - (trade.buy_price ?? close)) * trade.quantity),
    0,
  );
}

/** One Practice run: whole candles, with its controls, profit and trades. */
function PracticeRun({
  view,
  shown,
  disabled,
  speed,
  choose,
  run,
}: {
  view: PaperView;
  shown: NonNullable<PaperView["practice"]>["setups"][number];
  disabled: boolean;
  speed: number;
  choose: (speed: number) => void;
  run: (command: PracticeCommand) => void;
}) {
  const practice = view.practice!;
  const earlier = useEarlier(practiceApi.chart);
  const chart = useChart(
    earlier.load,
    shown.id,
    PRACTICE_CHART_MS,
    practice.run,
  );
  // The candle being looked at again. Without one, the newest is shown.
  const [back, look] = useState<string>();
  const [rolling, roll] = useState(false);
  const data = chart?.data;
  const count = data?.candles.length ?? 0;
  const found =
    data?.candles.findIndex((candle) => candle.start === back) ?? -1;
  const at = back === undefined ? count - 1 : Math.max(0, found);
  const past = back !== undefined && at < count - 1;
  const newest = data?.candles[count - 1];
  const length = newest ? Date.parse(newest.end) - Date.parse(newest.start) : 0;
  const running = practice.state === "playing" || practice.state === "paused";
  const row = view.setups.find((item) => item.id === shown.id);

  const show = (index: number) =>
    look(index >= count - 1 ? undefined : data?.candles[index].start);

  // Play after going back: run forward again, then carry on. The chart is read
  // several times a second, so the timer must not restart with each reading.
  const step = useRef(() => {});
  useEffect(() => {
    step.current = () => {
      if (at + 1 < count - 1) return look(data?.candles[at + 1].start);
      look(undefined);
      roll(false);
      if (practice.state === "paused") run({ action: "continue", speed });
    };
  });
  useEffect(() => {
    if (!rolling) return;
    // In real time a candle takes as long as it did in the market.
    const wait = speed ? CANDLE_MS / speed : length;
    const timer = window.setTimeout(() => step.current(), wait);
    return () => window.clearTimeout(timer);
  }, [rolling, at, speed, length]);

  const visible = data && count ? asOf(data, at) : data;
  const profit = visible && count ? profitOf(visible) : 0;
  const held = visible?.trades.find((trade) => !trade.sold_at);
  const latest = visible?.candles.at(-1);

  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Button
          disabled={
            disabled || rolling || (!past && practice.state !== "paused")
          }
          onClick={() =>
            past ? roll(true) : run({ action: "continue", speed })
          }
        >
          Play
        </Button>
        <Button
          variant="secondary"
          disabled={disabled || (!rolling && practice.state !== "playing")}
          onClick={() => (rolling ? roll(false) : run({ action: "pause" }))}
        >
          Pause
        </Button>
        <Button
          variant="outline"
          disabled={disabled || at <= 0}
          onClick={() => {
            roll(false);
            if (practice.state === "playing") run({ action: "pause" });
            show(at - 1);
          }}
        >
          Previous candle
        </Button>
        <Button
          variant="outline"
          disabled={disabled || (!past && !running)}
          onClick={() => {
            roll(false);
            if (past) show(at + 1);
            else run({ action: "next", speed });
          }}
        >
          Next candle
        </Button>
        <label className="flex items-center gap-2">
          Speed
          <select
            value={speed}
            onChange={(event) => {
              const next = Number(event.target.value);
              choose(next);
              if (practice.state === "playing")
                run({ action: "continue", speed: next });
            }}
          >
            {practice.speeds.map((value) => (
              <option key={value} value={value}>
                {value ? `${value}×` : "Real time"}
              </option>
            ))}
          </select>
        </label>
        <Button
          variant="outline"
          disabled={disabled}
          onClick={() => {
            if (
              !window.confirm(
                "Start again from zero? The practice money and trades are cleared.",
              )
            )
              return;
            look(undefined);
            roll(false);
            run({
              action: "start",
              setup: shown.id,
              date: practice.date ?? undefined,
              speed,
              money: practice.money,
            });
          }}
        >
          Restart
        </Button>
        <Button
          variant="outline"
          disabled={disabled || !running}
          onClick={() => run({ action: "stop" })}
        >
          Stop
        </Button>
      </div>
      <p role="status">
        Practice {practice.state} ·{" "}
        {past
          ? `Looking back at ${marketTime(data!.candles[at].start)}`
          : marketTime(view.now)}
      </p>
      <p className="mb-3 text-sm">
        {shown.name} · {shown.symbol} · {shown.candle} candles
        {running && row && ` · ${row.status}`}
        {running && row?.reason && ` · ${row.reason}`}
      </p>
      <ChartNotice chart={chart} />
      {visible && visible.candles.length > 0 && (
        <TradeChart
          key={`${shown.id} ${practice.run}`}
          data={visible}
          onNeedEarlier={() => earlier.more(data!)}
        />
      )}
      {view.account.opened && (
        <div className="my-3 grid grid-cols-2 gap-3 lg:grid-cols-5">
          <MetricCard
            label="Position"
            value={
              held
                ? `${held.quantity} at ${money(held.buy_price)}`
                : "No position"
            }
          />
          <MetricCard
            label="Stop"
            value={held && latest?.stop != null ? money(latest.stop) : "—"}
          />
          <MetricCard
            label="Target"
            value={held && latest?.target != null ? money(latest.target) : "—"}
          />
          <MetricCard label="Practice profit" value={gain(profit)} />
          <MetricCard
            label="Practice money now"
            value={money(view.account.starting + profit)}
          />
        </div>
      )}
      <Trades
        view={{ ...view, trades: visible?.trades ?? [] }}
        title="Practice trades"
      />
    </>
  );
}

/** Practice on saved prices: choose, start, then follow the candles. */
function PracticeScreen({
  locked,
  choose,
}: {
  locked: boolean;
  choose: (id: Section | "practice") => void;
}) {
  const page = useView(practiceApi.view, PRACTICE_POLL_MS);
  const [picked, pick] = useState<{
    setup?: string;
    date?: string;
    money?: string;
    speed?: number;
  }>({});
  const disabled = locked || page.unsure;
  const run = (command: PracticeCommand) =>
    void page.act(() => practiceApi.command(command));

  return (
    <Frame
      title="Paper Trading · Practice"
      current="practice"
      choose={choose}
      page={page}
      compact
    >
      {(view) => {
        const practice = view.practice!;
        const offered = practice.setups.filter((item) => item.last);
        const wanted = picked.setup ?? practice.setup;
        const setup =
          offered.find((item) => item.id === wanted) ?? offered.at(0);
        const date =
          picked.date ?? (practice.setup ? practice.date : setup?.last) ?? "";
        const funds = picked.money ?? String(practice.money);
        const speed = picked.speed ?? practice.speed;
        const started = practice.state !== "ready";
        const running =
          practice.state === "playing" || practice.state === "paused";
        const shown = practice.setups.find(
          (item) => item.id === practice.setup,
        );

        return (
          <>
            {practice.setups.length === 0 && noSetups}
            {practice.setups.length > 0 && offered.length === 0 && (
              <p>No saved candles were found for your setups.</p>
            )}

            {!running && setup && (
              <form
                aria-label="Start practice"
                className="mb-6 flex flex-wrap items-end gap-3"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (
                    !started ||
                    window.confirm(
                      "Start again from zero? The practice money and trades are cleared.",
                    )
                  )
                    run({
                      action: "start",
                      setup: setup.id,
                      date,
                      speed,
                      money: Number(funds),
                    });
                }}
              >
                <label className="flex flex-col gap-1">
                  Setup
                  <select
                    value={setup.id}
                    onChange={(event) =>
                      // Another stock has other saved days.
                      pick({
                        ...picked,
                        setup: event.target.value,
                        date:
                          offered.find((item) => item.id === event.target.value)
                            ?.last ?? undefined,
                      })
                    }
                  >
                    {offered.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  Date
                  <input
                    type="date"
                    required
                    value={date}
                    min={setup.first ?? undefined}
                    max={setup.last ?? undefined}
                    onChange={(event) =>
                      pick({ ...picked, date: event.target.value })
                    }
                  />
                </label>
                <label className="flex flex-col gap-1">
                  Starting money (₹)
                  <input
                    type="number"
                    required
                    min="1"
                    step="any"
                    value={funds}
                    onChange={(event) =>
                      pick({ ...picked, money: event.target.value })
                    }
                  />
                </label>
                <Button type="submit" disabled={disabled}>
                  Start practice
                </Button>
              </form>
            )}

            {started && shown && (
              <PracticeRun
                key={practice.run}
                view={view}
                shown={shown}
                disabled={disabled}
                speed={speed}
                choose={(next) => pick({ ...picked, speed: next })}
                run={run}
              />
            )}

            <details className="mt-4 text-sm">
              <summary>How Practice works</summary>
              <ul className="list-disc pl-5">
                {view.assumptions.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </details>
          </>
        );
      }}
    </Frame>
  );
}

export function PaperTradingPage({ locked = false }: { locked?: boolean }) {
  const [params, setParams] = useSearchParams();
  const choose = (id: Section | "practice") =>
    setParams(id === "practice" ? { mode: "practice" } : { section: id });
  return params.get("mode") === "practice" ? (
    <PracticeScreen locked={locked} choose={choose} />
  ) : (
    <RealScreen locked={locked} choose={choose} />
  );
}

function RealScreen({
  locked,
  choose: go,
}: {
  locked: boolean;
  choose: (id: Section | "practice") => void;
}) {
  const [params] = useSearchParams();
  const page = useView(paperApi.view, POLL_INTERVAL_MS);
  const { view, act } = page;
  const [chart, choose] = useState("");
  // The stock charted, for a setup with several.
  const [picked, pick] = useState("");
  const top = useRef<HTMLDivElement>(null);
  // The part first shown stays put when a switch is turned on or off.
  const [first, settle] = useState<Section>();

  if (view && !first)
    settle(view.on && view.account.opened ? "overview" : "controls");
  const asked = sections.find((s) => s.id === params.get("section"))?.id;
  const section = asked ?? first ?? "controls";

  const disabled = locked || page.unsure;
  const charted =
    view?.setups.find((setup) => setup.id === chart) ??
    view?.setups.find((setup) => setup.position || setup.held) ??
    view?.setups[0];
  const stock =
    charted?.stocks?.find((item) => item.instrument === picked) ??
    charted?.stocks?.find((item) => item.position) ??
    charted?.stocks?.[0];
  // What the chart page shows: the setup, or the one stock of it being charted.
  const looking = charted && (stock ? { ...charted, ...stock } : charted);
  const sell = (setup: PaperSetup) => {
    if (
      window.confirm(
        setup.stocks
          ? `Sell all ${setup.held} stocks of ${setup.name} now? It is turned off and they are sold at their next live prices.`
          : `Sell ${setup.name} now? It is turned off and sold at the next live price.`,
      )
    )
      void act(() => paperApi.sellNow(setup.id));
  };

  return (
    <Frame
      title="Paper Trading"
      current={section}
      choose={go}
      page={page}
      compact={section === "chart"}
      beside={
        section === "chart" && charted
          ? (view) => (
              <>
                <label className="flex items-center gap-2">
                  Setup
                  <select
                    value={charted.id}
                    onChange={(event) => choose(event.target.value)}
                  >
                    {view.setups.map((setup) => (
                      <option key={setup.id} value={setup.id}>
                        {setup.name}
                      </option>
                    ))}
                  </select>
                </label>
                {charted.stocks && stock && (
                  <label className="flex items-center gap-2">
                    Stock
                    <select
                      value={stock.instrument}
                      onChange={(event) => pick(event.target.value)}
                    >
                      {charted.stocks.map((item) => (
                        <option key={item.key} value={item.instrument}>
                          {item.symbol}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </>
            )
          : undefined
      }
    >
      {(view) => (
        <>
          {view.connection && (
            <p role="status" className="mb-4 text-amber-300">
              {view.connection} <Link to={logs}>Open Diagnostics</Link>
            </p>
          )}

          {section === "controls" && (
            <>
              <DashboardSection title="Switches">
                <div className="flex items-center gap-2">
                  <strong>Paper Trading</strong>
                  <Switch
                    label="Paper Trading"
                    checked={view.on}
                    disabled={disabled}
                    change={(on) => void act(() => paperApi.switchAll(on))}
                  />
                </div>
                {view.setups.length === 0 && noSetups}
                <ul className="mt-3 space-y-2">
                  {view.setups.map((setup) => (
                    <li
                      key={setup.id}
                      className="flex flex-wrap items-center gap-3"
                    >
                      <Switch
                        label={`Paper Trading for ${setup.name}`}
                        checked={setup.on}
                        disabled={disabled}
                        change={(on) =>
                          void act(() => paperApi.switchSetup(setup.id, on))
                        }
                      />
                      <strong>{setup.name}</strong>
                      <span className="text-sm">
                        {setup.symbol} · {setup.candle} candles · {setup.status}
                        {setup.reason && ` · ${setup.reason}`}
                      </span>
                      {setup.stocks && (
                        <div className="w-full space-y-1 pl-6">
                          <StockLimit
                            setup={setup}
                            disabled={disabled}
                            save={(count) =>
                              void act(() =>
                                paperApi.stockLimit(setup.id, count),
                              )
                            }
                          />
                          <Stocks
                            setup={setup}
                            chart={(instrument) => {
                              choose(setup.id);
                              pick(instrument);
                              go("chart");
                            }}
                          />
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              </DashboardSection>
              {!view.account.opened && !view.account.problem && (
                <StartMoney
                  disabled={disabled}
                  set={(amount) => void act(() => paperApi.startMoney(amount))}
                />
              )}
            </>
          )}

          {section === "overview" && (
            <>
              <Account view={view} />
              <DashboardSection title="Named setups">
                {view.setups.length === 0 ? (
                  noSetups
                ) : (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                    {view.setups.map((setup) => (
                      <Setup
                        key={setup.id}
                        setup={setup}
                        disabled={disabled}
                        choose={() => {
                          choose(setup.id);
                          go("chart");
                        }}
                        sell={() => sell(setup)}
                      />
                    ))}
                  </div>
                )}
              </DashboardSection>
            </>
          )}

          {section === "chart" &&
            (charted && looking ? (
              <>
                <div ref={top}>
                  <LiveChart
                    key={charted.id + (stock?.instrument ?? "")}
                    setup={charted.id}
                    stock={stock?.instrument}
                  />
                </div>
                <ChartOverview
                  view={view}
                  setup={looking}
                  open={(id) => {
                    choose(id);
                    top.current?.scrollIntoView?.();
                  }}
                />
              </>
            ) : (
              noSetups
            ))}

          {section === "orders" && <Orders view={view} />}
          {section === "trades" && (
            <Trades view={view} title="Trades · Simulated · Before fees" />
          )}
          {section === "daily" && <DailyList view={view} />}
          {section === "assumptions" && (
            <DashboardSection title="Assumptions">
              <ul className="list-disc pl-5 text-sm">
                {view.assumptions.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </DashboardSection>
          )}
        </>
      )}
    </Frame>
  );
}
