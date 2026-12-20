import {
  defaults as initialExecution,
  fromBars,
  compatible,
  type Settings,
} from "@/components/orderSettings";
import {
  BacktestBatches,
  BacktestPlan,
  type Plan,
  type Universe,
} from "@/components/BacktestPlan";
import { Orders, Assumptions } from "@/components/Orders";
import { CandleChart } from "@/components/ChartViews";
import { local, useMarket } from "@/components/useMarket";
import type { Book } from "@/pages/MarketPage";
import { Evidence } from "@/components/MarketEvidence";
import { useActivity } from "@/auth/useActivity";
import { useContext } from "react";
import { SessionContext } from "@/auth/session";
import { RecordsTable } from "@/components/RecordsTable";
import { InstrumentSelect } from "@/components/InstrumentSelect";
import { gain, money, rate as formatPercent, marketTime } from "@/lib/display";
import { useEffect, useState } from "react";

import { Link, useSearchParams, useLocation } from "react-router-dom";
import { ResearchActivities } from "@/components/ResearchActivities";
import { SavedBacktests } from "@/components/SavedBacktests";
import { PerformancePanel } from "@/PerformancePanel";
import { logs, System } from "@/diagnostics/system";
import { apiRequest, ApiRequestError } from "@/api/apiClient";
import {
  getBacktestConfig,
  getSavedBacktest,
  runBacktest,
} from "@/api/backtestApi";
import { AppLayout } from "@/app/AppLayout";
import { DashboardSection } from "@/components/dashboard/DashboardSection";
import { MetricCard } from "@/components/dashboard/MetricCard";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

import type {
  BacktestConfigResponse,
  BacktestRunRequest,
  BacktestRunResponse,
  BacktestSummary,
} from "@/types/backtest";

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiRequestError) {
    return error.message;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return fallback;
}

function toRfc3339(value: string, timeZone: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value);

  if (!match) {
    throw new Error("Start and end must use a valid date and time");
  }

  const [, year, month, day, hour, minute] = match;

  const utcGuess = new Date(
    Date.UTC(
      Number(year),
      Number(month) - 1,
      Number(day),
      Number(hour),
      Number(minute),
    ),
  );

  const timeZoneName = new Intl.DateTimeFormat("en-US", {
    timeZone,
    timeZoneName: "longOffset",
    hour: "2-digit",
  })
    .formatToParts(utcGuess)
    .find((part) => part.type === "timeZoneName")?.value;

  if (!timeZoneName) {
    throw new Error(`Unable to resolve timezone ${timeZone}`);
  }

  let offset: string;

  if (timeZoneName === "GMT") {
    offset = "+00:00";
  } else if (/^GMT[+-]\d{2}:\d{2}$/.test(timeZoneName)) {
    offset = timeZoneName.slice(3);
  } else {
    throw new Error(`Unsupported timezone offset ${timeZoneName}`);
  }

  return `${value}:00${offset}`;
}

function summaryItems(
  summary: BacktestSummary,
  hasSnapshot: boolean,
): Array<{
  label: string;
  value: string | number;
}> {
  const completed = [
    {
      label: "Completed Trades",
      value: summary.completed_trade_count,
    },
    {
      label: "Profitable Trades",
      value: summary.net_profitable_trade_count,
    },
    {
      label: "Losing Trades",
      value: summary.net_losing_trade_count,
    },
    {
      label: "Breakeven Trades",
      value: summary.net_breakeven_trade_count,
    },
    {
      label: "Profitable Trade Rate",
      value: formatPercent(summary.net_profitable_trade_rate_pct),
    },
  ];
  const returns = [
    {
      label: "Mean Positive Return",
      value: formatPercent(summary.mean_positive_instrument_return_pct),
    },
    {
      label: "Mean Negative Return",
      value: formatPercent(summary.mean_negative_instrument_return_pct),
    },
    {
      label: "Mean Instrument Return",
      value: formatPercent(summary.mean_instrument_return_pct),
    },
  ];
  const financial = [
    {
      label: "Gross Realized PnL",
      value: gain(summary.gross_realized_pnl),
    },
    {
      label: "Net Realized PnL",
      value: gain(summary.net_realized_pnl),
    },
    {
      label: "Mean Net PnL / Trade",
      value: gain(summary.mean_net_pnl_per_completed_trade),
    },
    {
      label: "Account PnL",
      value: gain(summary.account_pnl),
    },
    {
      label: "Account Return",
      value: formatPercent(summary.account_return_pct),
    },
  ];
  return [
    ...(hasSnapshot ? [] : [...completed, ...financial]),
    ...returns,
    {
      label: "Completed trade charges",
      value: money(summary.completed_trade_transaction_cost_total),
    },
    {
      label: "Max Equity Drawdown",
      value: formatPercent(summary.max_equity_drawdown_pct),
    },
  ];
}

const inputClassName =
  "h-8 w-full rounded-lg border border-slate-700 bg-transparent px-2.5 text-sm outline-none focus:border-slate-500";

export function BacktestPage({ locked = false }: { locked?: boolean }) {
  const { stale, status } = useContext(System);
  const unavailable = status?.services.some(
    (service) =>
      service.name === "Backtesting" && service.state === "Unavailable",
  );
  const auth = useContext(SessionContext);
  const [saved] = useState(() => auth?.forms.backtest?.values ?? {});
  const activity = useActivity();

  const [config, setConfig] = useState<BacktestConfigResponse | null>(null);

  const [loading, setLoading] = useState(true);

  const [configError, setConfigError] = useState<string | null>(null);

  const [runError, setRunError] = useState<string | null>(null);

  const [selectedInstrument, pin] = useState(saved.selectedInstrument ?? "");
  const [selectedSymbol, setSelectedSymbol] = useState("");

  const [selectedTimeframe, setSelectedTimeframe] = useState("");

  const [selectedStrategy, setSelectedStrategy] = useState("");

  const [execution, configure] = useState<Settings>(() =>
    saved.execution ? JSON.parse(saved.execution) : initialExecution,
  );
  const [overrides, adjust] = useState<Record<string, string>>(() =>
    JSON.parse(saved.overrides || "{}"),
  );
  const choice = config?.strategies.find((s) => s.id === selectedStrategy);
  const [selectedTimezone, setSelectedTimezone] = useState("");

  const [startValue, setStartValue] = useState(saved.startValue ?? "");

  const [endValue, setEndValue] = useState(saved.endValue ?? "");

  const [initialCapital, setInitialCapital] = useState(
    saved.initialCapital ?? "100000",
  );

  const [fastPeriod, setFastPeriod] = useState(saved.fastPeriod ?? "20");

  const [slowPeriod, setSlowPeriod] = useState(saved.slowPeriod ?? "50");

  const [backtestResult, setBacktestResult] =
    useState<BacktestRunResponse | null>(null);

  const [submission, track] = useState<{ activity: string; origin: string }>();
  const location = useLocation();
  const submitted =
    submission?.origin === location.key ? submission.activity : "";
  const [showSaved, setShowSaved] = useState(false);
  const [params, setParams] = useSearchParams();
  const evidence = params.get("evidence");
  const [retrieval, refetch] = useState(0);
  const [failed, fail] = useState<{ id: string; message: string }>();
  const [configRevision, retry] = useState(0);
  const resultId = backtestResult?.evidence_id;
  const opening =
    evidence != null && evidence !== resultId && failed?.id !== evidence;

  function openSaved(id: string) {
    track(undefined);
    setRunError(null);
    if (evidence === id) {
      fail(undefined);
      refetch((n) => n + 1);
    } else setParams({ evidence: id });
  }
  useEffect(() => {
    let current = true;
    if (evidence !== null) {
      getSavedBacktest(evidence).then(
        (result) => {
          if (current) {
            setBacktestResult(result);
            fail(undefined);
          }
        },
        (error) => {
          if (current)
            fail({
              id: evidence,
              message: errorMessage(error, "Saved result unavailable"),
            });
        },
      );
    }
    return () => {
      current = false;
    };
  }, [evidence, retrieval]);

  const [isRunning, setIsRunning] = useState(false);

  function edit(name: string, value: string, apply: (v: string) => void) {
    auth?.edit("backtest", {
      selectedSymbol,
      selectedInstrument,
      selectedStrategy,
      selectedTimeframe,
      selectedTimezone,
      startValue,
      endValue,
      initialCapital,
      fastPeriod,
      slowPeriod,
      overrides: JSON.stringify(overrides),
      execution: JSON.stringify(execution),
      [name]: value,
    });
    apply(value);
  }

  const [study, setStudy] = useState("");
  const [studies, setStudies] = useState<{
    ready: boolean;
    studies: { study_id: string; display_title: string }[];
  }>();
  const [submittedBatch, trackBatch] = useState("");
  const [loadedPlan, loadPlan] = useState<Plan>();
  const [extras, setExtras] = useState<{ start: string; end: string }[]>([]);
  const [sets, setSets] = useState<string[]>([]);
  const [universe, selectUniverse] = useState("");
  const [universeOpen, showUniverse] = useState(false);
  const { data: marketBook } = useMarket<Book>(
    universeOpen ? "/market?historical=true" : "",
  );
  const groups =
    marketBook?.records.filter(
      (record, i, all) =>
        record.request.members.length &&
        !record.request.deleted &&
        all.findIndex((other) => other.request.key === record.request.key) ===
          i,
    ) ?? [];
  const group = groups.find((record) => record.request.key === universe);
  const definition: Universe | undefined = group
    ? { group: group.request.key, revision: group.revision }
    : ["NIFTY 50", "NIFTY BANK", "SENSEX"].includes(universe)
      ? { index: universe }
      : universe === "NSE Equity"
        ? { exchange: "NSE", segment: "EQ" }
        : undefined;
  const [scope, setScope] = useState<{ symbol: string; id: string }[]>([]);
  const [other, setOther] = useState("");
  const [otherId, setOtherId] = useState("");
  const [extraStart, setExtraStart] = useState("");
  const [extraEnd, setExtraEnd] = useState("");
  const savedChoice = !!choice?.selection;
  useEffect(() => {
    if (!savedChoice) return;
    let active = true;
    apiRequest<NonNullable<typeof studies>>(
      "/strategies/studies",
      undefined,
      "Study list unavailable",
    ).then(
      (x) => {
        if (active) setStudies(x);
      },
      () => {
        if (active)
          setRunError("Study list unavailable. Check research settings.");
      },
    );
    return () => {
      active = false;
    };
  }, [savedChoice]);
  async function newStudy() {
    const display_title = window.prompt("Study name")?.trim();
    if (!display_title || !studies) return;
    try {
      const item = await apiRequest<{
        study_id: string;
        display_title: string;
      }>(
        "/research/studies",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ display_title }),
        },
        "Cannot create Study.",
      );
      setStudies({ ...studies, studies: [...studies.studies, item] });
      setStudy(item.study_id);
    } catch (e) {
      setRunError((e as Error).message);
    }
  }
  const [shortcut] = useState(() => params.get("strategy"));
  useEffect(() => {
    let current = true;
    async function loadConfig() {
      try {
        const data = await getBacktestConfig();

        if (!current) return;
        setConfig(data);
        const selection = shortcut ?? saved.selectedStrategy;
        const target = data.strategies.find((s) => s.id === selection);
        if (shortcut) {
          adjust({});
          if (!target?.selection)
            setRunError(
              "This revision or set is no longer available. Select it again.",
            );
        }
        const missing = [
          !shortcut &&
          saved.selectedStrategy &&
          !data.strategies.some((x) => x.id === saved.selectedStrategy)
            ? saved.selectedStrategy
            : "",
          saved.selectedTimeframe &&
          !data.timeframes.some((x) => x.id === saved.selectedTimeframe) &&
          !data.strategies.some(
            (x) => x.id === selection && x.interval === saved.selectedTimeframe,
          )
            ? saved.selectedTimeframe
            : "",
          saved.selectedTimezone &&
          !data.timezones.includes(saved.selectedTimezone)
            ? saved.selectedTimezone
            : "",
          saved.selectedSymbol &&
          !data.symbols.some((x) => x.symbol === saved.selectedSymbol)
            ? saved.selectedSymbol
            : "",
        ].filter(Boolean);
        if (missing.length)
          setRunError(
            "Unavailable saved choices: " +
              missing.join(", ") +
              ". Review the selection.",
          );

        setSelectedSymbol(
          data.symbols.some((item) => item.symbol === saved.selectedSymbol)
            ? saved.selectedSymbol
            : saved.selectedSymbol === undefined
              ? (data.symbols[0]?.symbol ?? "")
              : "",
        );

        setSelectedTimeframe(
          data.timeframes.some((item) => item.id === saved.selectedTimeframe)
            ? saved.selectedTimeframe
            : saved.selectedTimeframe === undefined
              ? (data.timeframes[0]?.id ?? "")
              : "",
        );

        setSelectedStrategy(
          target?.id ??
            (selection === undefined && !data.strategies[0]?.selection
              ? (data.strategies[0]?.id ?? "")
              : ""),
        );
        if (target?.selection) {
          pin(target.signal ?? "");
          setSelectedTimeframe(target.interval ?? "");
        }
        setSelectedTimezone(
          data.timezones.some((item) => item === saved.selectedTimezone)
            ? saved.selectedTimezone
            : saved.selectedTimezone === undefined
              ? (data.timezones[0] ?? "")
              : "",
        );
      } catch (error) {
        if (!current) return;
        setConfigError(
          errorMessage(error, "Failed to load backtest configuration"),
        );
      } finally {
        if (current) setLoading(false);
      }
    }

    void loadConfig();
    return () => {
      current = false;
    };
  }, [saved, configRevision, shortcut]);

  async function choosePeriod(preset: string) {
    if (!preset) return;
    try {
      const today = local(new Date().toISOString()).slice(0, 10);
      let start = today;
      let end = today;
      if (preset === "All available") {
        const bounds = await apiRequest<{
          start: string;
          end_exclusive: string;
        }>(
          "/backtesting/bounds?" +
            new URLSearchParams({
              instrument: selectedInstrument,
              resolution: execution.resolution,
            }),
          undefined,
          "History availability could not be verified.",
        );
        start = bounds.start;
        end = bounds.end_exclusive;
      } else if (preset === "Current year") {
        start = today.slice(0, 4) + "-01-01";
      } else {
        const date = new Date(today + "T00:00:00Z");
        const day = date.getUTCDate();
        date.setUTCDate(1);
        date.setUTCMonth(date.getUTCMonth() - Number(preset));
        const last = new Date(
          Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 1, 0),
        ).getUTCDate();
        date.setUTCDate(Math.min(day, last));
        start = date.toISOString().slice(0, 10);
      }
      if (start >= end) throw Error("Choose a period with completed dates.");
      const first = start + "T00:00";
      const until = end + "T00:00";
      setStartValue(first);
      setEndValue(until);
      setRunError(null);
      auth?.edit("backtest", { startValue: first, endValue: until });
    } catch (error) {
      setRunError((error as Error).message);
    }
  }

  async function handleRunBacktest() {
    setRunError(null);

    const capital = Number(initialCapital);

    const fast = Number(fastPeriod);
    const slow = Number(slowPeriod);

    if (
      !selectedSymbol ||
      !selectedTimeframe ||
      !selectedStrategy ||
      !selectedTimezone
    ) {
      setRunError("Select all required configuration values");
      return;
    }

    if (!startValue || !endValue) {
      setRunError("Start and end are required");
      return;
    }

    if (!Number.isFinite(capital) || capital <= 0) {
      setRunError("Initial capital must be greater than zero");
      return;
    }

    if (
      !choice?.selection &&
      (!Number.isInteger(fast) ||
        !Number.isInteger(slow) ||
        fast <= 0 ||
        slow <= 0 ||
        fast >= slow)
    ) {
      setRunError("SMA periods must be positive integers with fast < slow");
      return;
    }

    try {
      const start = toRfc3339(startValue, selectedTimezone);

      const end = toRfc3339(endValue, selectedTimezone);

      if (Date.parse(end) <= Date.parse(start)) {
        setRunError("End must be after start");
        return;
      }

      const payload: BacktestRunRequest = {
        symbol: selectedSymbol,
        ...(selectedInstrument ? { instrument_id: selectedInstrument } : {}),
        timeframe: choice?.selection ? execution.resolution : selectedTimeframe,
        strategy_id: choice?.selection?.identity ?? selectedStrategy,
        start,
        end,
        timezone: selectedTimezone,
        initial_capital: capital,
        strategy_params: choice?.selection
          ? { ...choice.selection, overrides, execution }
          : {
              fast_period: fast,
              slow_period: slow,
            },
      };

      setIsRunning(true);

      const result = await runBacktest(payload);

      if ("activity" in result) {
        track({ activity: result.activity, origin: location.key });
      } else {
        setBacktestResult(result);
      }
    } catch (error) {
      if (error instanceof ApiRequestError) activity.verify();
      setRunError(errorMessage(error, "Backtest execution failed"));
    } finally {
      setIsRunning(false);
    }
  }

  const capitalValid =
    Number.isFinite(Number(initialCapital)) && Number(initialCapital) > 0;
  const periodsValid =
    Number.isSafeInteger(Number(fastPeriod)) &&
    Number.isSafeInteger(Number(slowPeriod)) &&
    Number(fastPeriod) > 0 &&
    Number(fastPeriod) < Number(slowPeriod);
  const rangeValid = startValue && endValue && startValue < endValue;
  const dataset = backtestResult
    ? "Historical simulation · " +
      (resultId ?? backtestResult.run_id) +
      " · " +
      backtestResult.symbol
    : "";
  const canRun =
    !locked &&
    (choice?.selection
      ? Boolean(selectedInstrument && selectedSymbol)
      : config?.symbols.filter((item) => item.symbol === selectedSymbol)
          .length === 1) &&
    capitalValid &&
    (choice?.selection
      ? selectedTimeframe === choice.interval &&
        selectedInstrument === choice.signal &&
        compatible(choice.interval ?? "").includes(execution.resolution)
      : periodsValid) &&
    rangeValid &&
    Boolean(
      selectedSymbol &&
      selectedTimeframe &&
      selectedStrategy &&
      selectedTimezone &&
      startValue &&
      endValue,
    ) &&
    !isRunning &&
    !opening &&
    !activity.status &&
    !stale &&
    !unavailable;

  let formPlan: Plan | undefined;
  if (choice?.selection && study && canRun) {
    try {
      const periods = [{ start: startValue, end: endValue }, ...extras];
      const candidates = [
        { ...choice.selection, execution, overrides },
        ...config!.strategies
          .filter(
            (item) =>
              item.selection &&
              sets.includes(item.id) &&
              item.id !== choice.id &&
              item.selection.identity === choice.selection!.identity &&
              item.selection.revision === choice.selection!.revision,
          )
          .map((item) => ({ ...item.selection!, execution })),
      ];
      const primary = { symbol: selectedSymbol, id: selectedInstrument };
      const instruments = definition
        ? [primary]
        : [primary, ...scope.filter((item) => item.id !== primary.id)];
      const tests = instruments.flatMap((item) =>
        periods.flatMap((period) =>
          candidates.map((selection) => ({
            symbol: item.symbol,
            instrument_id: item.id,
            timeframe: execution.resolution,
            strategy_id: selection.identity,
            start: toRfc3339(period.start, selectedTimezone),
            end: toRfc3339(period.end, selectedTimezone),
            timezone: selectedTimezone,
            initial_capital: Number(initialCapital),
            strategy_params: selection,
          })),
        ),
      );
      if (
        tests.length <= 5000 &&
        tests.every((test) => Date.parse(test.start) < Date.parse(test.end))
      )
        formPlan = {
          study,
          tests,
          ...(definition ? { universe: definition } : {}),
        };
    } catch {
      // Invalid draft inputs remain editable, and cannot be submitted.
    }
  }

  return (
    <AppLayout>
      <main className="workspace-page">
        <div className="mb-6">
          <h1 className="mb-2 text-3xl font-bold">Backtest Workspace</h1>
          <p className="text-slate-400">
            Historical simulation · No real orders
          </p>
          <div className="actions mt-3">
            <Link className="diagnostic-link" to="/wfa">
              Walk-Forward Analysis (WFA)
            </Link>
            <Link className="diagnostic-link" to="/replay">
              Historical Replay
            </Link>
          </div>
        </div>

        {unavailable && (
          <p role="alert">
            Backtesting unavailable. Check research storage in Services.
          </p>
        )}
        {auth && (
          <Link
            className="diagnostic-link"
            to={
              logs +
              "?environment=Backtesting" +
              (selectedStrategy
                ? "&strategy=" + encodeURIComponent(selectedStrategy)
                : "")
            }
          >
            Strategy diagnostics
          </Link>
        )}
        {backtestResult && (runError || isRunning || opening || submitted) && (
          <p role="status">
            Showing a previous result. The latest request has no verified result
            yet.
          </p>
        )}
        {activity.status && (
          <p role="status">
            {activity.status}{" "}
            <button onClick={activity.verify}>Check status</button>
          </p>
        )}
        {activity.result && <p>{activity.result}</p>}
        {auth && <ResearchActivities submitted={submitted} open={openSaved} />}
        {auth && (
          <BacktestBatches
            open={openSaved}
            selected={submittedBatch}
            load={loadPlan}
          />
        )}
        {locked ? null : loading ? (
          <p role="status">Loading backtest configuration...</p>
        ) : configError || !config ? (
          <>
            <p role="alert">
              {configError ?? "Backtest configuration unavailable"}
            </p>
            <button
              onClick={() => {
                setConfigError(null);
                setLoading(true);
                retry((x) => x + 1);
              }}
            >
              Retry configuration
            </button>
          </>
        ) : (
          <DashboardSection title="Configuration">
            <Card>
              <CardContent className="p-6">
                <p className="mb-4 text-sm">
                  All inputs required · Capital in INR · SMA periods in bars
                </p>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
                  <div>
                    <div className="mb-2 text-sm text-slate-400">Market</div>

                    <div className="flex h-8 items-center rounded-lg border border-slate-800 px-2.5 text-sm">
                      {config.markets.map((market) => market.name).join(", ") ||
                        "-"}
                    </div>
                  </div>

                  <div>
                    <div className="mb-2 text-sm text-slate-400">Symbol</div>

                    <InstrumentSelect
                      identity={selectedInstrument}
                      at={startValue}
                      restore={(choice) => {
                        const dates = {
                          startValue: local(choice.at),
                          endValue: local(choice.through),
                        };
                        auth?.edit("backtest", {
                          selectedSymbol,
                          selectedInstrument: choice.signal,
                          selectedStrategy,
                          selectedTimeframe: choice.strategy,
                          selectedTimezone,
                          ...dates,
                          initialCapital,
                          fastPeriod,
                          slowPeriod,
                        });
                        pin(choice.signal);
                        setSelectedTimeframe(choice.strategy);
                        setStartValue(dates.startValue);
                        setEndValue(dates.endValue);
                      }}
                      pin={(id) => edit("selectedInstrument", id, pin)}
                      historical
                      symbols={config.symbols}
                      value={selectedSymbol}
                      choose={(value) =>
                        edit("selectedSymbol", value, setSelectedSymbol)
                      }
                    />
                    {selectedSymbol && selectedTimeframe && rangeValid && (
                      <Link
                        className="diagnostic-link"
                        to="/market"
                        state={{
                          historyRequest: {
                            instrument: selectedInstrument,
                            symbol: selectedSymbol,
                            interval: selectedTimeframe,
                            start: local(
                              toRfc3339(startValue, selectedTimezone),
                            ),
                            end: local(toRfc3339(endValue, selectedTimezone)),
                          },
                        }}
                      >
                        Check or obtain historical prices
                      </Link>
                    )}
                  </div>

                  <div>
                    <div className="mb-2 text-sm text-slate-400">Timeframe</div>

                    <Select
                      value={selectedTimeframe}
                      onValueChange={(value) =>
                        edit("selectedTimeframe", value, setSelectedTimeframe)
                      }
                    >
                      <SelectTrigger aria-label="Timeframe" className="w-full">
                        <SelectValue />
                      </SelectTrigger>

                      <SelectContent>
                        {choice?.interval &&
                          !config.timeframes.some(
                            (t) => t.id === choice.interval,
                          ) && (
                            <SelectItem value={choice.interval}>
                              {choice.interval}
                            </SelectItem>
                          )}
                        {config.timeframes.map((timeframe) => (
                          <SelectItem key={timeframe.id} value={timeframe.id}>
                            {timeframe.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div>
                    <div className="mb-2 text-sm text-slate-400">Strategy</div>

                    <Select
                      value={selectedStrategy}
                      onValueChange={(value) => {
                        const target = config.strategies.find(
                          (s) => s.id === value,
                        );
                        if (!target?.selection) {
                          edit("selectedStrategy", value, setSelectedStrategy);
                          return;
                        }
                        const selectedInstrument = target.signal ?? "";
                        const selectedTimeframe = target.interval ?? "";
                        setSelectedStrategy(value);
                        adjust({});
                        pin(selectedInstrument);
                        setSelectedTimeframe(selectedTimeframe);
                        setRunError(null);
                        auth?.edit("backtest", {
                          selectedInstrument,
                          selectedSymbol,
                          selectedTimeframe,
                          selectedStrategy: value,
                          selectedTimezone,
                          startValue,
                          endValue,
                          initialCapital,
                          fastPeriod,
                          slowPeriod,
                          overrides: "{}",
                          execution: JSON.stringify(execution),
                        });
                      }}
                    >
                      <SelectTrigger aria-label="Strategy" className="w-full">
                        <SelectValue />
                      </SelectTrigger>

                      <SelectContent>
                        {config.strategies.map((strategy) => (
                          <SelectItem key={strategy.id} value={strategy.id}>
                            {strategy.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div>
                    <div className="mb-2 text-sm text-slate-400">Timezone</div>

                    <Select
                      value={selectedTimezone}
                      onValueChange={(value) =>
                        edit("selectedTimezone", value, setSelectedTimezone)
                      }
                    >
                      <SelectTrigger aria-label="Timezone" className="w-full">
                        <SelectValue />
                      </SelectTrigger>

                      <SelectContent>
                        {config.timezones.map((timezone) => (
                          <SelectItem key={timezone} value={timezone}>
                            {timezone}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div>
                    <label
                      className="mb-2 block text-sm text-slate-400"
                      htmlFor="backtest-start"
                    >
                      Start
                    </label>

                    <input
                      required
                      id="backtest-start"
                      aria-label="Backtest start"
                      type="datetime-local"
                      className={inputClassName}
                      value={startValue}
                      onChange={(event) =>
                        edit("startValue", event.target.value, setStartValue)
                      }
                    />
                  </div>

                  <div>
                    <label
                      className="mb-2 block text-sm text-slate-400"
                      htmlFor="backtest-end"
                    >
                      End
                    </label>

                    <input
                      required
                      id="backtest-end"
                      aria-label="Backtest end"
                      type="datetime-local"
                      className={inputClassName}
                      aria-invalid={Boolean(
                        startValue && endValue && !rangeValid,
                      )}
                      value={endValue}
                      onChange={(event) =>
                        edit("endValue", event.target.value, setEndValue)
                      }
                    />
                    {startValue && endValue && !rangeValid && (
                      <p role="alert" className="text-red-400">
                        End must be after start.
                      </p>
                    )}
                  </div>

                  <div>
                    <label
                      className="mb-2 block text-sm text-slate-400"
                      htmlFor="initial-capital"
                    >
                      Initial Capital
                    </label>

                    <input
                      required
                      id="initial-capital"
                      aria-label="Initial capital"
                      type="text"
                      inputMode="decimal"
                      className={inputClassName}
                      aria-invalid={Boolean(!capitalValid)}
                      value={initialCapital}
                      onChange={(event) =>
                        edit(
                          "initialCapital",
                          event.target.value,
                          setInitialCapital,
                        )
                      }
                    />
                    {!capitalValid && (
                      <p role="alert" className="text-red-400">
                        Enter a positive amount in INR.
                      </p>
                    )}
                  </div>

                  {choice?.selection ? (
                    <div className="col-span-full">
                      <p>
                        {choice.name} · {choice.signal} · {choice.interval}
                      </p>
                      {(selectedInstrument !== choice.signal ||
                        selectedTimeframe !== choice.interval ||
                        !compatible(choice.interval ?? "").length) && (
                        <p role="alert">
                          Choose a supported instrument and interval that match
                          the revision.
                        </p>
                      )}
                      <Assumptions
                        interval={choice.interval ?? ""}
                        value={execution}
                        set={(next) =>
                          edit("execution", JSON.stringify(next), (v) =>
                            configure(JSON.parse(v)),
                          )
                        }
                      />
                      {Object.entries(choice.values ?? {}).map(
                        ([name, value]) => (
                          <label className="block" key={name}>
                            {name} · Source {value}
                            <input
                              className={inputClassName}
                              disabled={!choice.configurable?.includes(name)}
                              value={overrides[name] ?? value}
                              onChange={(e) => {
                                const next = {
                                  ...overrides,
                                  [name]: e.target.value,
                                };
                                edit("overrides", JSON.stringify(next), (v) =>
                                  adjust(JSON.parse(v)),
                                );
                              }}
                            />
                          </label>
                        ),
                      )}
                      <button
                        onClick={() =>
                          edit("overrides", "{}", () => adjust({}))
                        }
                      >
                        Reset to source values
                      </button>
                    </div>
                  ) : !config.strategies.length ? (
                    <Link to="/strategies" className="diagnostic-link">
                      Create a strategy to run a Backtest
                    </Link>
                  ) : config.strategies[0].selection ? (
                    <p>Choose an exact revision and settings to continue.</p>
                  ) : (
                    <>
                      {" "}
                      <div>
                        <label
                          className="mb-2 block text-sm text-slate-400"
                          htmlFor="fast-period"
                        >
                          SMA Fast Period
                        </label>

                        <input
                          required
                          id="fast-period"
                          aria-label="SMA fast period"
                          type="number"
                          min="1"
                          step="1"
                          className={inputClassName}
                          value={fastPeriod}
                          onChange={(event) =>
                            edit(
                              "fastPeriod",
                              event.target.value,
                              setFastPeriod,
                            )
                          }
                        />
                      </div>
                      <div>
                        <label
                          className="mb-2 block text-sm text-slate-400"
                          htmlFor="slow-period"
                        >
                          SMA Slow Period
                        </label>

                        <input
                          required
                          id="slow-period"
                          aria-label="SMA slow period"
                          type="number"
                          min="1"
                          step="1"
                          className={inputClassName}
                          aria-invalid={Boolean(!periodsValid)}
                          value={slowPeriod}
                          onChange={(event) =>
                            edit(
                              "slowPeriod",
                              event.target.value,
                              setSlowPeriod,
                            )
                          }
                        />
                        {!periodsValid && (
                          <p role="alert" className="text-red-400">
                            Use positive whole periods with fast below slow.
                          </p>
                        )}
                      </div>
                    </>
                  )}
                </div>

                {choice?.selection && (
                  <section className="mt-4">
                    <label htmlFor="backtest-study" className="mr-2">
                      Study
                    </label>
                    <select
                      id="backtest-study"
                      className="bg-slate-900 p-2"
                      value={study}
                      disabled={isRunning}
                      onChange={(e) => setStudy(e.target.value)}
                    >
                      <option value="">Choose an active Study</option>
                      {studies?.studies.map((s) => (
                        <option
                          disabled={!studies.ready}
                          key={s.study_id}
                          value={s.study_id}
                        >
                          {s.display_title} · {s.study_id.slice(-8)}
                        </option>
                      ))}
                    </select>
                    {studies?.ready ? (
                      <button
                        type="button"
                        onClick={newStudy}
                        disabled={isRunning}
                      >
                        Create Study
                      </button>
                    ) : (
                      <p>
                        Registered research requires verified instrument and
                        provider bindings.
                      </p>
                    )}
                    <label className="block">
                      Historical date range
                      <select
                        value=""
                        onChange={(event) =>
                          void choosePeriod(event.target.value)
                        }
                      >
                        <option value="">
                          Custom dates or select a preset
                        </option>
                        {[
                          [1, "Last month"],
                          [3, "Last 3 months"],
                          [6, "Last 6 months"],
                          [12, "Last year"],
                          [36, "Last 3 years"],
                          [60, "Last 5 years"],
                          [120, "Last 10 years"],
                        ].map(([value, label]) => (
                          <option key={value} value={value}>
                            {label}
                          </option>
                        ))}
                        <option>Current year</option>
                        <option disabled={!selectedInstrument}>
                          All available
                        </option>
                      </select>
                    </label>
                    <p>
                      Date presets use completed exchange dates. The ending
                      midnight marks the start of the following day.
                    </p>
                    <details
                      className="space-y-2"
                      onToggle={(event) =>
                        showUniverse(event.currentTarget.open)
                      }
                    >
                      <summary>Additional independent tests</summary>
                      <label>
                        Instrument population
                        <select
                          value={universe}
                          onChange={(event) =>
                            selectUniverse(event.target.value)
                          }
                        >
                          <option value="">Selected instruments</option>
                          {["NIFTY 50", "NIFTY BANK", "SENSEX"].map((index) => (
                            <option key={index} value={index}>
                              {index} historical membership
                            </option>
                          ))}
                          <option value="NSE Equity">NSE Equity segment</option>
                          {groups.map((item) => (
                            <option
                              key={item.request.key}
                              value={item.request.key}
                            >
                              {item.request.name} · Fixed revision{" "}
                              {item.revision}
                            </option>
                          ))}
                        </select>
                      </label>
                      {group && (
                        <p>
                          A fixed list can exclude instruments that left the
                          universe during the historical period.
                        </p>
                      )}
                      <p>
                        Add compatible instruments, periods and named parameter
                        sets. The same capital is used separately for each test.
                      </p>
                      <InstrumentSelect
                        symbols={config.symbols}
                        value={other}
                        choose={setOther}
                        identity={otherId}
                        pin={setOtherId}
                        historical
                        at={startValue}
                      />
                      <button
                        type="button"
                        disabled={
                          !other ||
                          !otherId ||
                          otherId === selectedInstrument ||
                          scope.some((item) => item.id === otherId)
                        }
                        onClick={() =>
                          setScope([...scope, { symbol: other, id: otherId }])
                        }
                      >
                        Add instrument
                      </button>
                      {scope.map((item) => (
                        <p key={item.id}>
                          {item.symbol}{" "}
                          <button
                            type="button"
                            onClick={() =>
                              setScope(
                                scope.filter((value) => value.id !== item.id),
                              )
                            }
                          >
                            Remove instrument
                          </button>
                        </p>
                      ))}
                      <label>
                        Additional start{" "}
                        <input
                          type="datetime-local"
                          aria-label="Additional start"
                          value={extraStart}
                          onChange={(event) =>
                            setExtraStart(event.target.value)
                          }
                        />
                      </label>
                      <label>
                        Additional end{" "}
                        <input
                          type="datetime-local"
                          aria-label="Additional end"
                          value={extraEnd}
                          onChange={(event) => setExtraEnd(event.target.value)}
                        />
                      </label>
                      <button
                        type="button"
                        disabled={
                          !extraStart ||
                          extraEnd <= extraStart ||
                          [
                            { start: startValue, end: endValue },
                            ...extras,
                          ].some(
                            (p) => p.start === extraStart && p.end === extraEnd,
                          )
                        }
                        onClick={() =>
                          setExtras([
                            ...extras,
                            { start: extraStart, end: extraEnd },
                          ])
                        }
                      >
                        Add period
                      </button>
                      {extras.map((item) => (
                        <p key={item.start + item.end}>
                          {item.start} to {item.end}{" "}
                          <button
                            type="button"
                            onClick={() =>
                              setExtras(extras.filter((p) => p !== item))
                            }
                          >
                            Remove period
                          </button>
                        </p>
                      ))}
                      {config.strategies
                        .filter(
                          (item) =>
                            item.id !== choice.id &&
                            item.selection?.selected &&
                            item.selection.identity ===
                              choice.selection!.identity &&
                            item.selection.revision ===
                              choice.selection!.revision,
                        )
                        .map((item) => (
                          <label key={item.id} className="block">
                            <input
                              type="checkbox"
                              checked={sets.includes(item.id)}
                              onChange={(event) =>
                                setSets(
                                  event.target.checked
                                    ? [...sets, item.id]
                                    : sets.filter((id) => id !== item.id),
                                )
                              }
                            />{" "}
                            {item.name}
                          </label>
                        ))}
                    </details>
                  </section>
                )}
                {runError ? (
                  <div
                    className="mt-5 rounded-lg border border-red-900/70 bg-red-950/30 p-3 text-sm text-red-300"
                    role="alert"
                  >
                    {runError}
                  </div>
                ) : null}

                {auth && (choice?.selection || loadedPlan) && (
                  <>
                    {loadedPlan && (
                      <p>
                        Using a loaded configuration.{" "}
                        <button
                          type="button"
                          onClick={() => loadPlan(undefined)}
                        >
                          Return to current inputs
                        </button>
                      </p>
                    )}
                    <BacktestPlan
                      plan={loadedPlan ?? formPlan}
                      load={loadPlan}
                      submitted={trackBatch}
                    />
                  </>
                )}
                <div className="mt-6 flex flex-wrap gap-3">
                  {!choice?.selection &&
                    config.strategies.some((item) => !item.selection) && (
                      <Button
                        onClick={(event) => {
                          if (event.detail <= 1) void handleRunBacktest();
                        }}
                        disabled={!canRun}
                      >
                        {isRunning ? "Running..." : "Run Backtest"}
                      </Button>
                    )}
                  <Button
                    variant="outline"
                    disabled={isRunning}
                    onClick={() => {
                      if (
                        !window.confirm(
                          "Reset these inputs to defaults? Saved inputs stay unchanged until you save.",
                        )
                      )
                        return;
                      const defaults = {
                        selectedSymbol: config.symbols[0]?.symbol ?? "",
                        selectedTimeframe: config.timeframes[0]?.id ?? "",
                        selectedStrategy: config.strategies[0]?.selection
                          ? ""
                          : (config.strategies[0]?.id ?? ""),
                        selectedTimezone: config.timezones[0] ?? "",
                        initialCapital: "100000",
                        fastPeriod: "20",
                        slowPeriod: "50",
                        startValue: "",
                        endValue: "",
                      };
                      setSelectedSymbol(defaults.selectedSymbol);
                      pin("");
                      configure(initialExecution);
                      setSelectedTimeframe(defaults.selectedTimeframe);
                      setSelectedStrategy(defaults.selectedStrategy);
                      adjust({});
                      setSelectedTimezone(defaults.selectedTimezone);
                      setInitialCapital(defaults.initialCapital);
                      setFastPeriod(defaults.fastPeriod);
                      setSlowPeriod(defaults.slowPeriod);
                      setStartValue("");
                      setEndValue("");
                      setRunError(null);
                      auth?.edit("backtest", defaults);
                    }}
                  >
                    Reset defaults
                  </Button>
                </div>
              </CardContent>
            </Card>
          </DashboardSection>
        )}

        <div className="mb-5 space-y-3">
          <Button variant="outline" onClick={() => setShowSaved(!showSaved)}>
            {showSaved ? "Hide saved Backtests" : "Browse saved Backtests"}
          </Button>
          {showSaved && (
            <SavedBacktests
              key={backtestResult?.evidence_id}
              onOpen={openSaved}
              disabled={isRunning}
            />
          )}
          {opening && <p role="status">Opening saved Backtest…</p>}
          {failed && failed.id === evidence && (
            <p role="alert">
              {failed.message}{" "}
              <button onClick={() => openSaved(evidence)}>Retry result</button>
            </p>
          )}
        </div>

        <DashboardSection title="Results">
          {!backtestResult || (auth && resultId !== evidence) ? (
            <Card>
              <CardContent className="p-6 text-slate-400">
                {isRunning
                  ? "Running backtest..."
                  : evidence !== null
                    ? "Select a saved result to inspect it."
                    : "Run a backtest or choose a saved result."}
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-6" key={dataset}>
              <p>
                Simulated results · Account return on initial capital ·
                Instrument return on entry price · Drawdown from the preceding
                equity peak
              </p>
              {backtestResult.evidence_status !== "ACCEPTED" && (
                <p role="alert">
                  Incomplete evidence. Review diagnostics before using these
                  results.
                </p>
              )}
              {backtestResult.evidence_id && (
                <div className="space-y-2 break-all text-sm">
                  <Evidence id={backtestResult.evidence_id} />
                  {auth?.owner && !!backtestResult.bar_records?.length && (
                    <CandleChart
                      mode="Backtest"
                      trades={backtestResult.trades}
                      symbol={backtestResult.symbol}
                      timeframe={backtestResult.timeframe}
                      records={backtestResult.bar_records}
                      result={backtestResult.evidence_id}
                      cursor={backtestResult.bar_records.length - 1}
                    />
                  )}
                  {backtestResult.attempt_id && (
                    <Link
                      className="diagnostic-link"
                      to={
                        logs +
                        "?activity=" +
                        encodeURIComponent(backtestResult.attempt_id)
                      }
                    >
                      Activity diagnostics
                    </Link>
                  )}
                  <div>
                    Evidence {backtestResult.evidence_status} ·{" "}
                    {backtestResult.evidence_id}
                  </div>
                  {backtestResult.attempt_id && (
                    <div>Attempt {backtestResult.attempt_id}</div>
                  )}
                  <Orders
                    key={backtestResult.evidence_id}
                    events={fromBars(backtestResult.bar_records)}
                    activity={[
                      "Backtest",
                      backtestResult.attempt_id,
                      backtestResult.evidence_id,
                    ].join(" ")}
                  />
                  {backtestResult.strategy_params && (
                    <div>
                      Recorded parameters ·{" "}
                      {Object.entries(
                        (backtestResult.strategy_params.values as Record<
                          string,
                          string
                        >) ?? backtestResult.strategy_params,
                      )
                        .map(
                          ([name, value]) =>
                            name.replaceAll("_", " ") + " " + String(value),
                        )
                        .join(" · ")}
                    </div>
                  )}
                  <Link
                    className="text-sky-400 underline"
                    to={`/replay?evidence=${encodeURIComponent(backtestResult.evidence_id)}`}
                  >
                    Replay this Backtest
                  </Link>
                </div>
              )}
              <Card>
                <CardContent className="p-6">
                  <div className="grid grid-cols-1 gap-4 text-sm md:grid-cols-2 xl:grid-cols-4">
                    <div>
                      <div className="text-slate-400">Run ID</div>
                      <div className="mt-1 break-all font-medium">
                        {backtestResult.run_id}
                      </div>
                    </div>

                    <div>
                      <div className="text-slate-400">Status</div>
                      <div className="mt-1 font-medium">
                        {backtestResult.status}
                      </div>
                    </div>

                    <div>
                      <div className="text-slate-400">Symbol / Timeframe</div>
                      <div className="mt-1 font-medium">
                        {backtestResult.symbol} / {backtestResult.timeframe}
                      </div>
                    </div>

                    <div>
                      <div className="text-slate-400">Strategy</div>
                      <div className="mt-1 font-medium">
                        {backtestResult.strategy_id}
                      </div>
                    </div>

                    <div>
                      <div className="text-slate-400">Start</div>
                      <div className="mt-1 font-medium">
                        {marketTime(backtestResult.start)}
                      </div>
                    </div>

                    <div>
                      <div className="text-slate-400">End</div>
                      <div className="mt-1 font-medium">
                        {marketTime(backtestResult.end)}
                      </div>
                    </div>

                    <div>
                      <div className="text-slate-400">Timezone</div>
                      <div className="mt-1 font-medium">
                        {backtestResult.timezone}
                      </div>
                    </div>
                  </div>
                </CardContent>
              </Card>

              {backtestResult.bar_records?.length ? (
                <PerformancePanel
                  dataset={dataset}
                  records={backtestResult.bar_records}
                  cursor={backtestResult.bar_records.length - 1}
                />
              ) : backtestResult.bar_records ? (
                <p>
                  Initial capital {money(backtestResult.initial_capital)} · No
                  recorded candles.
                </p>
              ) : (
                <p>Complete executions and incurred charges are unavailable.</p>
              )}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
                {summaryItems(
                  backtestResult.summary,
                  Boolean(backtestResult.bar_records?.length),
                ).map((item) => (
                  <MetricCard
                    key={item.label}
                    label={item.label}
                    value={item.value}
                  />
                ))}
              </div>

              <Card>
                <CardContent className="p-6">
                  <div className="mb-4 text-sm font-semibold text-slate-300">
                    Equity Curve
                  </div>

                  {backtestResult.equity_curve.length === 0 ? (
                    <div className="text-sm text-slate-400">
                      No equity points were returned.
                    </div>
                  ) : (
                    <RecordsTable
                      rows={backtestResult.equity_curve}
                      name="Equity"
                      dataset={dataset}
                      columns={[
                        {
                          label: "Timestamp",
                          type: "time",
                          get: (r) => r.timestamp,
                        },
                        {
                          label: "Equity (INR)",
                          type: "amount",
                          get: (r) => r.equity,
                        },
                      ]}
                    />
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-6">
                  <div className="mb-4 text-sm font-semibold text-slate-300">
                    Completed Trades
                  </div>

                  {backtestResult.trades.length === 0 ? (
                    <div className="text-sm text-slate-400">
                      No completed trades were produced for this run.
                    </div>
                  ) : (
                    <RecordsTable
                      rows={backtestResult.trades}
                      name="Trades"
                      dataset={dataset}
                      columns={[
                        { label: "Symbol", get: (r) => r.symbol },
                        { label: "Direction", get: (r) => r.direction },
                        { label: "Quantity", get: (r) => r.quantity },
                        {
                          label: "Entry",
                          type: "time",
                          get: (r) => r.entry_time,
                        },
                        {
                          label: "Entry price (INR)",
                          type: "price",
                          get: (r) => r.entry_price,
                        },
                        {
                          label: "Stop (INR)",
                          type: "price",
                          get: (r) => r.stop_price,
                        },
                        {
                          label: "Exit",
                          type: "time",
                          get: (r) => r.exit_time,
                        },
                        {
                          label: "Exit price (INR)",
                          type: "price",
                          get: (r) => r.exit_price,
                        },
                        { label: "Exit reason", get: (r) => r.exit_reason },
                        {
                          label: "Gross realized PnL (INR)",
                          type: "change",
                          get: (r) => r.gross_pnl,
                          sum: true,
                        },
                        {
                          label: "Charges (INR)",
                          type: "amount",
                          get: (r) => r.transaction_cost,
                          sum: true,
                        },
                        {
                          label: "Net realized PnL (INR)",
                          type: "change",
                          get: (r) => r.net_pnl,
                          sum: true,
                        },
                        {
                          label: "Instrument return (%)",
                          type: "percent",
                          get: (r) => r.instrument_return_pct,
                        },
                      ]}
                    />
                  )}
                </CardContent>
              </Card>
            </div>
          )}
        </DashboardSection>
      </main>
    </AppLayout>
  );
}
