import { useContext, useEffect, useState } from "react";
import { useBlocker, useNavigate, useSearchParams } from "react-router-dom";
import { AppLayout } from "@/app/AppLayout";
import { savedAt, write } from "@/app/workspace";
import { SessionContext } from "@/auth/session";
import { Dialog } from "@/auth/Dialogs";
import { CandleChart } from "@/components/ChartViews";
import { Section } from "./Sections";
import { Names, post, type Review, type Draft } from "./model";
import { Library } from "./Library";
import { NamedSetups } from "./NamedSetups";
import "./strategies.css";

const sections = [
  "Basic information",
  "Market and instruments",
  "Entry and exit",
  "Position sizing",
  "Protection and risk",
  "Schedule",
  "Parameters",
  "Review and save",
];
function locate(field: string) {
  if (/sizes/.test(field)) return 3;
  if (/protections|limits/.test(field)) return 4;
  if (/long|short|exit|entry/.test(field)) return 2;
  if (/schedules|cutoff|leave/.test(field)) return 5;
  if (/signal|interval|execution|rule/.test(field)) return 1;
  if (/parameter/.test(field)) return 6;
  return 0;
}
function Builder({ id }: { id: string }) {
  const session = useContext(SessionContext)!;
  const key = `strategy/${id}` as const;
  const form = session.forms[key]!;
  const draft: Draft = JSON.parse(form.values.definition);
  const [section, go] = useState(0),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [review, show] = useState<Review>(),
    [leaving, leave] = useState(false),
    [chart, inspect] = useState(false);
  const navigate = useNavigate();
  const blocker = useBlocker(!!form.dirty || busy);
  useEffect(() => {
    if (
      blocker.state === "blocked" &&
      leaving &&
      !session.saving &&
      !form.dirty
    )
      blocker.proceed();
  }, [blocker, leaving, session.saving, form.dirty]);
  function edit(value: Draft) {
    show(undefined);
    fail("");
    session.edit(key, { definition: JSON.stringify(value) });
  }
  async function check() {
    go(7);
    fail("");
    wait(true);
    try {
      show(await post<Review>("review", draft));
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function finalize() {
    if (
      form.dirty ||
      !form.saved ||
      form.base === undefined ||
      !review ||
      review.issues.length
    )
      return;
    fail("");
    wait(true);
    try {
      await post(id + "/save", {
        version: form.version,
        base: form.base,
        request: crypto.randomUUID(),
        values: null,
      });
      leave(true);
      navigate("/strategies", { replace: true });
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function clear() {
    if (
      !window.confirm(
        "Remove the unfinished draft and local edits? Saved revisions stay intact.",
      )
    )
      return;
    wait(true);
    try {
      await write(key, form.version, null, form.base);
      session.reload(key);
      leave(true);
      navigate("/strategies", { replace: true });
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  const r = draft.rules,
    sides = [r.long, r.short].filter(Boolean);
  const started = [
    !!draft.name && r.style,
    (draft.execution_mode || (r.signal && r.interval && (r.execution || r.rule))) && sides.length,
    sides.length && sides.every((s) => s?.entry && s.exit),
    sides.length && sides.every((s) => s?.sizes?.length),
    sides.length && sides.every((s) => s?.protectionEnabled === false || s?.protections?.length),
    r.schedules?.length,
    true,
    review && !review.issues.length,
  ];
  const locked = session.saving || busy;
  return (
    <Names.Provider value={draft.parameters.map((p) => p.name).filter(Boolean)}>
      {blocker.state === "blocked" && (!leaving || form.dirty) && (
        <Dialog
          title="Leave strategy?"
          busy={locked}
          close={() => {
            leave(false);
            blocker.reset();
          }}
        >
          <p>Save keeps a draft. Only Save Strategy finalizes a revision.</p>
          <div className="actions">
            <button
              disabled={locked}
              onClick={() => {
                leave(true);
                session.save();
              }}
            >
              Save and continue
            </button>
            <button
              disabled={locked}
              onClick={() => {
                session.reload(key);
                blocker.proceed();
              }}
            >
              Discard unsaved edits
            </button>
            <button
              disabled={locked}
              onClick={() => {
                leave(false);
                blocker.reset();
              }}
            >
              Stay
            </button>
          </div>
        </Dialog>
      )}
      <header className="actions">
        <h1>{draft.name || "Create Strategy"}</h1>
        <button disabled={locked} onClick={() => navigate("/strategies")}>
          Cancel
        </button>
        <button disabled={locked || !form.dirty} onClick={session.save}>
          Save Draft
        </button>
        {form.saved && (
          <button disabled={locked} onClick={clear}>
            Discard draft
          </button>
        )}
        <button className="primary" disabled={busy} onClick={check}>
          Validate
        </button>
      </header>
      <p role="status">
        {form.dirty
          ? session.saving
            ? "Saving draft…"
            : "Unsaved changes"
          : form.saved
            ? "Draft saved"
            : "Ready to edit"}{" "}
        {form.saved ? " · " + savedAt(form.saved) : ""}
        {form.revision ? " · Last finalized revision " + form.revision : ""}
      </p>
      {form.current !== form.base && (
        <p role="alert">
          The original changed. Review the saved revision before continuing.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {r.signal && (
        <>
          <button aria-expanded={chart} onClick={() => inspect(!chart)}>
            {chart ? "Hide chart" : "Inspect historical chart"}
          </button>
          {chart && (
            <section>
              <p>Chart studies and zoom are independent of these rules.</p>
              <CandleChart
                key={r.signal}
                draft={draft}
                mode="Market"
                timeframe={r.interval}
                listing={r.signal}
              />
            </section>
          )}
        </>
      )}
      <div className="builder">
        <nav aria-label="Strategy sections">
          {sections.map((s, i) => (
            <button
              key={s}
              aria-current={section === i ? "step" : undefined}
              disabled={busy}
              onClick={() => (i === 7 ? check() : go(i))}
            >
              {i + 1}. {s}
              {!started[i] && i !== 7 ? " · Unfinished" : ""}
            </button>
          ))}
        </nav>
        <fieldset key={section} disabled={busy}>
          <legend>{sections[section]}</legend>
          {section !== 7 ? (
            <>
              <Section d={draft} section={section} set={edit} />
              <button
                className="primary"
                onClick={() => (section === 6 ? check() : go(section + 1))}
              >
                Next section
              </button>
            </>
          ) : (
            review && (
              <>
                <p>
                  {draft.name} · {draft.category} ·{" "}
                  {form.dirty ? "Unsaved edits" : "Saved inputs"}
                </p>
                {review.issues.map((e, i) => (
                  <button
                    key={i}
                    onClick={() => go(locate(e.field || e.message))}
                  >
                    {e.field} {e.message}
                  </button>
                ))}
                {!review.issues.length && (
                  <>
                    <p>
                      Requires at least {review.history} completed candles.
                      Activity readiness is checked separately.
                    </p>
                    <ol>
                      {review.summary?.map((t, i) => (
                        <li key={i}>{t}</li>
                      ))}
                    </ol>
                    {review.alternatives && (
                      <p>
                        {review.alternatives.total} combinations before
                        exclusions ·{" "}
                        {review.alternatives.excluded ??
                          "Narrow choices to preview"}{" "}
                        excluded{" "}
                        {review.alternatives.examples
                          .map((x) =>
                            Object.entries(x)
                              .map(([k, v]) => k + " = " + v)
                              .join(", "),
                          )
                          .join(" / ")}
                      </p>
                    )}
                    {Object.entries(review.values ?? {}).map(([k, v]) => (
                      <p key={k}>
                        {k} = {v}
                      </p>
                    ))}
                    {form.dirty && <p>Save the draft before finalizing.</p>}
                    <button
                      className="primary"
                      disabled={
                        locked ||
                        !!form.dirty ||
                        !form.saved ||
                        form.current !== form.base
                      }
                      onClick={finalize}
                    >
                      Save Strategy
                    </button>
                  </>
                )}
              </>
            )
          )}
        </fieldset>
      </div>
    </Names.Provider>
  );
}

export default function Strategies() {
  const [params] = useSearchParams();
  const id = params.get("edit");
  const setups = params.get("setups");
  return (
    <AppLayout>
      <main className="strategies">
        {id && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(id) ? (
          <Builder key={id} id={id} />
        ) : setups ? (
          <NamedSetups key={setups} id={setups} />
        ) : (
          <Library />
        )}
      </main>
    </AppLayout>
  );
}
