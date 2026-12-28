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
import { ResultPicker } from "./ResultPicker";
import { ResultSection } from "./ResultSections";
import { tested, title, useResultRows } from "./results";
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
  // The result shown by default stays put when a newer one arrives.
  const [anchor, setAnchor] = useState<{ pinned: string; seen: string }>();
  if (rows && !anchor) {
    const newest = rows[0]?.evidence_id ?? "";
    setAnchor({ pinned: newest, seen: newest });
  }
  const selected = evidence ?? (anchor?.pinned || rows?.[0]?.evidence_id) ?? "";
  const asked = params.get("section");
  const section: Section | undefined = isSection(asked)
    ? asked
    : evidence
      ? "overview"
      : anchor
        ? anchor.pinned
          ? "overview"
          : "start"
        : error
          ? "start"
          : undefined;
  const newest = rows?.[0]?.evidence_id;
  if (anchor && newest && newest === evidence && newest !== anchor.seen) {
    setAnchor({ ...anchor, seen: newest });
  }
  const fresh = !!anchor && !!newest && newest !== anchor.seen && newest !== evidence;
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

  function go(next: Section, id = evidence) {
    setParams(id ? { evidence: id, section: next } : { section: next });
    document.getElementById("workspace")?.scrollTo?.(0, 0);
  }
  const choose = (id: string) => go(showsResult(section) ? section! : "overview", id);
  function acknowledge(open: boolean) {
    setAnchor({ pinned: anchor!.pinned, seen: newest! });
    if (open) choose(newest!);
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
              rows={rows}
              selected={selected}
              choose={choose}
              all={(query) => {
                changeView((current) => ({ ...current, query: query || current.query, page: 0 }));
                go("past");
              }}
            />
          </>
        ),
        end: <SectionButton current={section} choose={go} items={sections} />,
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
            started={(activity) => {
              report(activity);
              go("progress");
            }}
          />
        </div>

        <div className="market" hidden={section !== "progress"}>
          {submitted && <p role="status">Backtest accepted. Follow the activity below.</p>}
          <ResearchActivities submitted={submitted} open={choose} />
        </div>

        {section === "past" && (
          <div className="market">
            <PastResults rows={rows ?? []} selected={selected} view={view} change={changeView} open={choose} />
          </div>
        )}

        {showsResult(section) && (
          <>
            {!selected && (
              <p>
                No result yet. <button onClick={() => go("start")}>Start Backtest</button>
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
                  {row ? title(row) + " · " + tested(row) : result.symbol + " · " + result.timeframe} · Simulated ·{" "}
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
