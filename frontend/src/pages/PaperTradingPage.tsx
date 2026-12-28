import { useContext, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { ApiRequestError } from "@/api/apiClient";
import { paperApi, type PaperSetup, type PaperView } from "@/api/paperViewApi";
import { AppLayout } from "@/app/AppLayout";
import { CandleChart } from "@/components/ChartViews";
import { DashboardSection } from "@/components/dashboard/DashboardSection";
import { MetricCard } from "@/components/dashboard/MetricCard";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { logs, System } from "@/diagnostics/system";
import { gain, marketTime, money } from "@/lib/display";

const POLL_INTERVAL_MS = 2000;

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
        <MetricCard label={"Today's profit" + old} value={gain(account.today)} />
      </div>
    </DashboardSection>
  );
}

function Setup({
  setup,
  disabled,
  chosen,
  choose,
  change,
  sell,
}: {
  setup: PaperSetup;
  disabled: boolean;
  chosen: boolean;
  choose: () => void;
  change: (on: boolean) => void;
  sell: () => void;
}) {
  const held = setup.position;
  return (
    <Card role="group" aria-label={setup.name}>
      <CardContent className="space-y-2 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <strong>{setup.name}</strong>
          <Switch
            label={`Paper Trading for ${setup.name}`}
            checked={setup.on}
            disabled={disabled}
            change={change}
          />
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
          Last price {money(setup.price)}
          {setup.price_at && ` at ${marketTime(setup.price_at)}`}
          {setup.price_old && " · Old price"}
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
          {held && setup.price_old && " · uses an old price"}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" aria-pressed={chosen} onClick={choose}>
            {chosen ? "Hide chart" : "Show chart"}
          </Button>
          {held && (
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
  rows: { key: string; cells: (string | number)[] }[];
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

function History({ view }: { view: PaperView }) {
  return (
    <>
      <Table
        title="Orders"
        empty="No Paper orders yet."
        heads={["Time", "Setup", "Order", "Quantity", "Price", "Status", "Reason"]}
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
      <Table
        title="Trades · Simulated · Before fees"
        empty="No Paper trades yet."
        heads={[
          "Setup",
          "Quantity",
          "Bought",
          "Buy price",
          "Sold",
          "Sell price",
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
            trade.profit === null ? "Open" : gain(trade.profit),
          ],
        }))}
      />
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
    </>
  );
}

export function PaperTradingPage({ locked = false }: { locked?: boolean }) {
  const { stale } = useContext(System);
  const [view, show] = useState<PaperView | null>(null);
  const [refreshError, lost] = useState("");
  const [actionError, refuse] = useState("");
  const [busy, work] = useState(false);
  const [chart, choose] = useState("");
  // A slower, earlier read must never replace the result of a later switch.
  const turn = useRef(0);

  useEffect(() => {
    let live = true;
    let timer = 0;
    async function poll() {
      const asked = turn.current;
      try {
        const latest = await paperApi.view();
        if (live && asked === turn.current) {
          show(latest);
          lost("");
        }
      } catch (error) {
        if (live) lost(message(error));
      }
      if (live) timer = window.setTimeout(poll, POLL_INTERVAL_MS);
    }
    void poll();
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, []);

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

  const disabled = locked || busy || stale || !!refreshError || !view;
  const chosen = view?.setups.find((setup) => setup.id === chart);

  return (
    <AppLayout>
      <main className="workspace-page">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="mb-1 text-3xl font-bold">Paper Trading</h1>
            <p>Simulated · Before fees · No real order is placed.</p>
          </div>
          {view && (
            <div className="flex items-center gap-2">
              <strong>Paper Trading</strong>
              <Switch
                label="Paper Trading"
                checked={view.on}
                disabled={disabled}
                change={(on) => void act(() => paperApi.switchAll(on))}
              />
            </div>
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
            {view.connection && (
              <p role="status" className="mb-4 text-amber-300">
                {view.connection} <Link to={logs}>Open Diagnostics</Link>
              </p>
            )}
            {view.account.problem && (
              <p role="alert" className="mb-4 text-red-400">
                {view.account.problem} <Link to={logs}>Open Diagnostics</Link>
              </p>
            )}
            {!view.account.opened && !view.account.problem && (
              <StartMoney
                disabled={disabled}
                set={(amount) => void act(() => paperApi.startMoney(amount))}
              />
            )}
            <Account view={view} />

            <DashboardSection title="Named setups">
              {view.setups.length === 0 ? (
                <p>
                  Save a named setup on a strategy first. Every named setup that
                  Backtest can run appears here.{" "}
                  <Link to="/backtest">Open Backtesting</Link>
                </p>
              ) : (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {view.setups.map((setup) => (
                    <Setup
                      key={setup.id}
                      setup={setup}
                      disabled={disabled}
                      chosen={setup.id === chart}
                      choose={() =>
                        choose(setup.id === chart ? "" : setup.id)
                      }
                      change={(on) =>
                        void act(() => paperApi.switchSetup(setup.id, on))
                      }
                      sell={() => {
                        if (
                          window.confirm(
                            `Sell ${setup.name} now? It is turned off and sold at the next live price.`,
                          )
                        )
                          void act(() => paperApi.sellNow(setup.id));
                      }}
                    />
                  ))}
                </div>
              )}
            </DashboardSection>

            {chosen && (
              <DashboardSection title={`Price chart · ${chosen.name}`}>
                <CandleChart
                  key={chosen.id}
                  mode="Paper"
                  listing={chosen.instrument}
                  symbol={chosen.symbol}
                  paper={{
                    strategy_name: chosen.name,
                    unrealized_pnl: chosen.position
                      ? ((chosen.price ?? chosen.position.entry_price) -
                          chosen.position.entry_price) *
                        chosen.position.quantity
                      : null,
                    active_position: chosen.position
                      ? {
                          symbol: chosen.symbol,
                          direction: "LONG",
                          entry_time: chosen.position.entry_time ?? "",
                          entry_price: chosen.position.entry_price,
                          quantity: chosen.position.quantity,
                          stop_price: chosen.position.stop,
                        }
                      : null,
                  }}
                />
              </DashboardSection>
            )}

            <History view={view} />
            <DashboardSection title="Assumptions">
              <ul className="list-disc pl-5 text-sm">
                {view.assumptions.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </DashboardSection>
          </>
        )}
      </main>
    </AppLayout>
  );
}
