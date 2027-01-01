import { useContext, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { apiRequest } from "@/api/apiClient";
import { AppLayout } from "@/app/AppLayout";
import { SessionContext } from "@/auth/session";
import { PastResults } from "@/backtest/PastResults";
import { ResultPicker } from "@/backtest/ResultPicker";
import { tested, title, type Row } from "@/backtest/results";
import { runKey, runOf, useRunEntries } from "@/backtest/runs";
import { SectionButton } from "@/backtest/SectionButton";
import { SetupForm } from "@/backtest/SetupForm";
import { StockRuns } from "@/backtest/StockRuns";
import { useSavedView } from "@/backtest/useSavedView";
import { ResearchActivities } from "@/components/ResearchActivities";
import { logs } from "@/diagnostics/system";
import { isSection, sections, showsResult, type Section } from "./sections";
import { WalkForwardSection, type WalkResult } from "./WalkForwardSections";
import "@/backtest/backtest.css";

const address = "/walk-forward/results";

/** Saved Walk-Forward results, newest first. */
function useWalkRows() {
  const [rows, set] = useState<Row[]>();
  const [error, fail] = useState("");
  const [tick, refresh] = useState(0);
  useEffect(() => {
    let current = true;
    apiRequest<Row[]>(address, undefined, "Saved Walk-Forward results are unavailable.").then(
      (items) => {
        if (!current) return;
        fail("");
        set(Array.isArray(items) ? items : []);
      },
      (e: Error) => {
        if (current) fail(e.message);
      },
    );
    return () => {
      current = false;
    };
  }, [tick]);
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") refresh((n) => n + 1);
    }, 15_000);
    return () => window.clearInterval(timer);
  }, []);
  return { rows, error, reload: () => refresh((n) => n + 1) };
}

export function WalkForwardScreen() {
  const auth = useContext(SessionContext);
  const [params, setParams] = useSearchParams();
  const asked = params.get("section");
  const chosen = params.get("result");
  const { rows, error, reload } = useWalkRows();
  // A run of several stocks is one entry in the lists.
  const grouped = useRunEntries(rows, true);
  const { entries, member } = grouped;
  // The result or run shown by default stays put when a newer one arrives.
  const [anchor, setAnchor] = useState<{ pinned: string; seen: string }>();
  const finished = entries.find((e) => !e.group?.run.waiting)?.evidence_id;
  if (grouped.ready && !anchor) {
    setAnchor({ pinned: entries[0]?.evidence_id ?? "", seen: finished ?? "" });
  }
  const pinned = anchor?.pinned || entries[0]?.evidence_id || "";
  const selected = chosen ?? (runOf(pinned) ? "" : pinned);
  // With nothing asked for, a latest run opens on its table of all stocks.
  const run = params.get("run") ?? (!asked && !chosen ? runOf(anchor?.pinned ?? "") : "");
  const section: Section | undefined = isSection(asked)
    ? asked
    : chosen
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
  const boxed = tableOpen ? runKey(run) : !chosen ? (parent ? runKey(parent.id) : selected || pinned) : selected;
  const onScreen = tableOpen ? runKey(run) : selected;
  if (anchor && finished && finished === onScreen && finished !== anchor.seen) {
    setAnchor({ ...anchor, seen: finished });
  }
  const fresh =
    !!anchor && !!finished && finished !== anchor.seen && finished !== onScreen &&
    !(parent && finished === runKey(parent.id));
  const [submitted, report] = useState("");
  const [view, changeView] = useSavedView("walk-forward-results");
  const [loaded, load] = useState<{ id: string; result?: WalkResult; error?: string }>();
  const [attempt, retry] = useState(0);
  const needed = showsResult(section) && selected;
  const have = loaded?.id === selected && !!loaded.result;

  useEffect(() => {
    if (!needed || have) return;
    let current = true;
    apiRequest<WalkResult>(
      address + "/" + encodeURIComponent(needed),
      undefined,
      "This saved Walk-Forward is unavailable.",
    ).then(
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

  function go(next: Section, id = chosen, stocks = run) {
    setParams({ ...(id ? { result: id } : {}), ...(stocks ? { run: stocks } : {}), section: next });
    document.getElementById("workspace")?.scrollTo?.(0, 0);
  }
  const choose = (id: string) => {
    reload();
    if (runOf(id)) go("past", "", runOf(id));
    else go(showsResult(section) ? section! : "overview", id);
  };
  // The section buttons open the lists; an entry in a list opens its table.
  const jump = (next: Section) => go(next, chosen, next === "past" || next === "progress" ? "" : run);
  function acknowledge(open: boolean) {
    setAnchor({ pinned: anchor!.pinned, seen: finished! });
    if (open) choose(finished!);
  }

  const row = rows?.find((r) => r.evidence_id === selected);
  const shown = loaded?.id === selected ? loaded : undefined;
  const result = shown?.result;
  const name = sections.find((s) => s.id === section)?.name;

  return (
    <AppLayout
      hideOnScroll
      header={{
        center: (
          <>
            <span className="page-name">Walk-Forward</span>
            <ResultPicker
              rows={rows && entries}
              selected={boxed}
              stock={member.get(selected)}
              choose={choose}
              all={(query) => {
                changeView((current) => ({ ...current, query: query || current.query, page: 0 }));
                go("past", chosen, "");
              }}
            />
          </>
        ),
        end: <SectionButton current={section} choose={jump} items={sections} label="Walk-Forward sections" />,
      }}
    >
      <main className="backtest-screen">
        <h1>{name ?? "Walk-Forward"}</h1>
        {error && (
          <p role="alert">
            {error} <button onClick={reload}>Retry</button>
          </p>
        )}
        {!section && <p role="status">Loading…</p>}

        <div className="market" hidden={section !== "start"}>
          <p>
            Choose a saved setup and dates. The setup is run over successive windows of 300 candles, then
            the next 150. All orders are simulated.
          </p>
          <SetupForm
            draftName="walk-forward-setup"
            title="Walk-Forward"
            endpoint="/walk-forward/start"
            started={(activity, stocks) => {
              report(activity);
              grouped.reload();
              go("progress", chosen, stocks ?? "");
            }}
          />
        </div>

        <div className="market" hidden={section !== "progress"}>
          {submitted && <p role="status">Walk-Forward accepted. Follow the activity below.</p>}
          {section === "progress" && run && (
            <StockRuns walk selected={run} back={() => go("progress", chosen, "")} backLabel="All runs" open={choose} />
          )}
          <ResearchActivities
            walk
            submitted={submitted}
            open={choose}
            runs={grouped.runs}
            only={section === "progress" ? run : ""}
            openRun={(next) => go("progress", chosen, next)}
            changed={grouped.reload}
          />
        </div>

        {section === "past" && (
          <div className="market">
            {run ? (
              <StockRuns walk selected={run} back={() => go("past", chosen, "")} backLabel="All past results" open={choose} />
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
                No result yet. <button onClick={() => go("start")}>Start Walk-Forward</button>
              </p>
            )}
            {parent && (
              <p>
                <button className="past-back" onClick={() => go("past", chosen, parent.id)}>
                  ‹ All stocks of {parent.name}
                </button>
              </p>
            )}
            {selected && !shown && <p role="status">Opening saved Walk-Forward…</p>}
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
                  {row ? title(member.get(selected) ?? row) + " · " + tested(row) : result.symbol + " · " + result.interval} · Simulated ·
                  Before fees
                </p>
                {!!result.coverage?.gaps?.length && section !== "data" && (
                  <p role="alert">Incomplete candle coverage. See Data &amp; Assumptions.</p>
                )}
                <WalkForwardSection key={result.id} section={section!} result={result} />
              </>
            )}
          </>
        )}

        {section === "tools" && (
          <ul className="market tool-list">
            <li>
              <Link to="/wfa?view=studies">Study Walk-Forward</Link>
              <span>The earlier Walk-Forward for trials of a registered study.</span>
            </li>
            <li>
              <Link to="/backtest">Backtest</Link>
              <span>Test a named setup over one period.</span>
            </li>
            {auth && (
              <li>
                <Link to={logs + "?environment=WFA"}>Strategy diagnostics</Link>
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
