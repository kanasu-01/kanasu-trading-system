import { useContext, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { getSavedBacktest } from "@/api/backtestApi";
import { AppLayout } from "@/app/AppLayout";
import { SessionContext } from "@/auth/session";
import { ResearchActivities } from "@/components/ResearchActivities";
import { logs } from "@/diagnostics/system";
import type { BacktestRunResponse } from "@/types/backtest";
import { SetupForm } from "./SetupForm";
import { PastResults } from "./PastResults";
import { StockRuns } from "./StockRuns";
import { ResultPicker } from "./ResultPicker";
import { ResultSection } from "./ResultSections";
import { tested, title, useResultRows } from "./results";
import { runKey, runOf, useRunEntries } from "./runs";
import { useSavedView } from "./useSavedView";
import { SectionButton } from "./SectionButton";
import { isSection, sections, showsResult, type Section } from "./sections";
import "./backtest.css";

type Loaded = { id: string; result?: BacktestRunResponse; error?: string };

export function BacktestScreen() {
  const auth = useContext(SessionContext);
  const [params, setParams] = useSearchParams();
  const evidence = params.get("evidence");
  // Figures wait while a result is opening, so the two checks do not compete.
  const [opening, setOpening] = useState(false);
  const { rows, error, reload } = useResultRows(opening);
  // A run of several stocks is one entry in the lists.
  const grouped = useRunEntries(rows, false);
  const { entries, member } = grouped;
  // The result or run shown by default stays put when a newer one arrives.
  const [anchor, setAnchor] = useState<{ pinned: string; seen: string }>();
  const finished = entries.find((e) => !e.group?.run.waiting)?.evidence_id;
  if (grouped.ready && !anchor) {
    setAnchor({ pinned: entries[0]?.evidence_id ?? "", seen: finished ?? "" });
  }
  const pinned = anchor?.pinned || entries[0]?.evidence_id || "";
  const selected = evidence ?? (runOf(pinned) ? "" : pinned);
  const asked = params.get("section");
  // With nothing asked for, a latest run opens on its table of all stocks.
  const run = params.get("run") ?? (!asked && !evidence ? runOf(anchor?.pinned ?? "") : "");
  const section: Section | undefined = isSection(asked)
    ? asked
    : evidence
      ? "overview"
      : run
        ? "past"
        : anchor
          ? anchor.pinned
            ? "overview"
            : "start"
          : error
            ? "start"
            : undefined;
  const parent = member.get(selected)?.group?.run;
  const tableOpen = !!run && (section === "past" || section === "progress");
  // The box names the run while its table, or no particular stock of it, is chosen.
  const boxed = tableOpen ? runKey(run) : !evidence ? (parent ? runKey(parent.id) : selected || pinned) : selected;
  const onScreen = tableOpen ? runKey(run) : selected;
  if (anchor && finished && finished === onScreen && finished !== anchor.seen) {
    setAnchor({ ...anchor, seen: finished });
  }
  const fresh =
    !!anchor && !!finished && finished !== anchor.seen && finished !== onScreen &&
    !(parent && finished === runKey(parent.id));
  const [submitted, report] = useState("");
  const [view, changeView] = useSavedView();
  const [loaded, load] = useState<Loaded>();
  const [attempt, retry] = useState(0);
  const needed = showsResult(section) && selected;
  const have = loaded?.id === selected && !!loaded.result;
  const waiting = !section || (!!needed && loaded?.id !== selected);
  if (waiting !== opening) setOpening(waiting);

  useEffect(() => {
    if (!needed || have) return;
    let current = true;
    getSavedBacktest(needed).then(
      (result) => {
        if (current) load({ id: needed, result });
      },
      (e: Error) => {
        if (current) load({ id: needed, error: e.message });
      },
    );
    return () => {
      current = false;
    };
  }, [needed, have, attempt]);

  function go(next: Section, id = evidence, stocks = run) {
    setParams({ ...(id ? { evidence: id } : {}), ...(stocks ? { run: stocks } : {}), section: next });
    document.getElementById("workspace")?.scrollTo?.(0, 0);
  }
  const choose = (id: string) =>
    runOf(id) ? go("past", "", runOf(id)) : go(showsResult(section) ? section! : "overview", id);
  // The section buttons open the lists; an entry in a list opens its table.
  const jump = (next: Section) => go(next, evidence, next === "past" || next === "progress" ? "" : run);
  function acknowledge(open: boolean) {
    setAnchor({ pinned: anchor!.pinned, seen: finished! });
    if (open) choose(finished!);
  }

  const row = rows?.find((r) => r.evidence_id === selected);
  const shown = loaded?.id === selected ? loaded : undefined;
  const result = shown?.result;
  const gaps = result?.standalone?.coverage.gaps?.length;
  const name = sections.find((s) => s.id === section)?.name;

  return (
    <AppLayout
      hideOnScroll
      header={{
        center: (
          <>
            <span className="page-name">Backtest</span>
            <ResultPicker
              rows={rows && entries}
              selected={boxed}
              stock={member.get(selected)}
              choose={choose}
              all={(query) => {
                changeView((current) => ({ ...current, query: query || current.query, page: 0 }));
                go("past", evidence, "");
              }}
            />
          </>
        ),
        end: <SectionButton current={section} choose={jump} items={sections} />,
      }}
    >
      <main className="backtest-screen">
        <h1>{name ?? "Backtest"}</h1>
        {error && (
          <p role="alert">
            {error} <button onClick={reload}>Retry</button>
          </p>
        )}
        {!section && <p role="status">Loading…</p>}

        <div className="market" hidden={section !== "start"}>
          <p>Choose a saved setup and dates. All orders are simulated.</p>
          <SetupForm
            started={(activity, stocks) => {
              report(activity);
              grouped.reload();
              go("progress", evidence, stocks ?? "");
            }}
          />
        </div>

        <div className="market" hidden={section !== "progress"}>
          {submitted && <p role="status">Backtest accepted. Follow the activity below.</p>}
          {section === "progress" && run && (
            <StockRuns selected={run} back={() => go("progress", evidence, "")} backLabel="All runs" open={choose} />
          )}
          <ResearchActivities
            submitted={submitted}
            open={choose}
            runs={grouped.runs}
            only={section === "progress" ? run : ""}
            openRun={(next) => go("progress", evidence, next)}
            changed={grouped.reload}
          />
        </div>

        {section === "past" && (
          <div className="market">
            {run ? (
              <StockRuns selected={run} back={() => go("past", evidence, "")} backLabel="All past results" open={choose} />
            ) : (
              <PastResults rows={entries} selected={boxed} view={view} change={changeView} open={choose} />
            )}
          </div>
        )}

        {showsResult(section) && (
          <>
            {!selected && runOf(pinned) && (
              <p>
                Choose a stock in the table to see its result.{" "}
                <button onClick={() => go("past", "", runOf(pinned))}>Open all stocks</button>
              </p>
            )}
            {!selected && !runOf(pinned) && (
              <p>
                No result yet. <button onClick={() => go("start")}>Start Backtest</button>
              </p>
            )}
            {parent && (
              <p>
                <button className="past-back" onClick={() => go("past", evidence, parent.id)}>
                  ‹ All stocks of {parent.name}
                </button>
              </p>
            )}
            {selected && !shown && <p role="status">Opening saved Backtest…</p>}
            {shown?.error && (
              <p role="alert">
                {shown.error}{" "}
                <button
                  onClick={() => {
                    load(undefined);
                    retry((n) => n + 1);
                  }}
                >
                  Retry result
                </button>
              </p>
            )}
            {result && (
              <>
                <p className="result-line">
                  {row ? title(member.get(selected) ?? row) + " · " + tested(row) : result.symbol + " · " + result.timeframe} · Simulated ·{" "}
                  {result.standalone ? "Profit before fees" : "Profit after recorded charges"}
                </p>
                {!!gaps && section !== "data" && <p role="alert">Incomplete candle coverage. See Data &amp; Assumptions.</p>}
                {result.evidence_status !== "ACCEPTED" && (
                  <p role="alert">Incomplete evidence. Review diagnostics before using these results.</p>
                )}
                <ResultSection key={result.evidence_id} section={section!} result={result} />
              </>
            )}
          </>
        )}

        {section === "tools" && (
          <ul className="market tool-list">
            <li>
              <Link to="/backtest?view=studies">Studies and batch Backtesting</Link>
              <span>Test many stocks, periods or settings together.</span>
            </li>
            <li>
              <Link to={"/replay" + (selected ? "?evidence=" + encodeURIComponent(selected) : "")}>Historical Replay</Link>
              <span>Step through a saved test candle by candle.</span>
            </li>
            <li>
              <Link to="/wfa">Walk-Forward Analysis</Link>
              <span>Check a strategy over successive periods.</span>
            </li>
            {auth && (
              <li>
                <Link to={logs + "?environment=Backtesting"}>Strategy diagnostics</Link>
                <span>Technical log for finding problems.</span>
              </li>
            )}
          </ul>
        )}

        {fresh && (
          <div className="new-result" role="status">
            New result ready
            <button onClick={() => acknowledge(true)}>Open</button>
            <button onClick={() => acknowledge(false)}>Later</button>
          </div>
        )}
      </main>
    </AppLayout>
  );
}
