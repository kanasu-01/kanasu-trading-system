import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useEffectEvent,
  useState,
  useRef,
} from "react";
import {
  Routes,
  Route,
  Link,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { Navigation, useNavigationMode, titles } from "./app/navigation";
import { AppLayout } from "./app/AppLayout";
import { WalkForwardRoute } from "./pages/WalkForwardRoute";
import { studyWalkForward } from "./pages/studyWalkForward";
const BacktestPage = lazy(() =>
  import("./pages/BacktestPage").then((m) => ({ default: m.BacktestPage })),
);
const NamedBacktest = lazy(() => import("./pages/NamedBacktest"));
import { PaperTradingPage } from "./pages/PaperTradingPage";
import { PortfolioPage } from "./pages/PortfolioPage";
import { HomePage } from "./pages/HomePage";
import { ControlPanelPage } from "./pages/ControlPanelPage";
import { Account } from "./auth/Account";
import { Login, Dialog } from "./auth/Dialogs";
import {
  SessionContext,
  type FormName,
  type Forms,
  type Inputs,
} from "./auth/session";
import { useSession } from "./auth/useSession";
import { readInputs, saveInputs, savedAt } from "./app/workspace";
import { useStartup } from "./app/useStartup";
const SettingsPage = lazy(() =>
  import("./app/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);

const MarketPage = lazy(() =>
  import("./pages/MarketPage").then((m) => ({ default: m.MarketPage })),
);

const ReplayPage = lazy(() =>
  import("./pages/ReplayPage").then((module) => ({
    default: module.ReplayPage,
  })),
);

import { SystemPage } from "./diagnostics/Services";
import { Monitor } from "./diagnostics/Monitor";
import { system, logs } from "./diagnostics/system";

const Strategies = lazy(() => import("./strategies/Strategies"));
const privatePages = {
  "/strategies": (
    <Suspense fallback={<AppLayout>Loading strategies…</AppLayout>}>
      <Strategies />
    </Suspense>
  ),
  "/settings": (
    <Suspense fallback={<AppLayout>Loading Settings…</AppLayout>}>
      <SettingsPage />
    </Suspense>
  ),
  "/market": (
    <Suspense fallback={<AppLayout>Loading Market Data…</AppLayout>}>
      <MarketPage />
    </Suspense>
  ),
  "/control-panel": <ControlPanelPage />,
  [system]: <SystemPage />,
  [logs]: <SystemPage showLogs />,
  "/backtest": (
    <Suspense fallback={<AppLayout>Loading Backtesting…</AppLayout>}>
      <NamedBacktest />
    </Suspense>
  ),
  "/replay": (
    <Suspense
      fallback={
        <AppLayout>
          <p>Loading Replay…</p>
        </AppLayout>
      }
    >
      <ReplayPage />
    </Suspense>
  ),
  "/wfa": <WalkForwardRoute />,
  "/paper": <PaperTradingPage />,
  "/portfolio": <PortfolioPage />,
  "/account": <Account />,
};

export default function App() {
  const pathname = useLocation().pathname.replace(/\/+$/, "") || "/";
  const navigation = useNavigationMode();
  useEffect(() => {
    document.title =
      (Object.hasOwn(titles, pathname)
        ? titles[pathname]
        : "Page unavailable") + " · Kanasu";
  }, [pathname]);
  const navigate = useNavigate();
  const [forms, setForms] = useState<Forms>({});
  const [confirm, ask] = useState(false);
  const [saving, wait] = useState(false);
  const [missing, unavailable] = useState<FormName>();
  const [error, report] = useState("");
  const [conflict, setConflict] = useState<FormName>();
  const [revision, reload] = useState(0);
  const epoch = useRef(0);
  const [savedMessage, notify] = useState("");
  const [ready, load] = useState("");
  useEffect(() => {
    if (!savedMessage) return;
    const timer = setTimeout(() => notify(""), 8000);
    return () => clearTimeout(timer);
  }, [savedMessage]);
  const reset = useCallback(() => {
    epoch.current++;
    unavailable(undefined);
    problem(undefined);
    inspect(undefined);
    notify("");
    setForms({});
    load("");
    setConflict(undefined);
    report("");
    ask(false);
    navigate("/", { replace: true });
  }, [navigate]);
  const session = useSession(reset);
  const authenticated = !!session.owner;
  const startup = useStartup(authenticated);
  const [failed, problem] = useState<FormName>();
  const [remote, inspect] = useState<Inputs>();
  const protectedRoute = Object.hasOwn(privatePages, pathname);
  const workspaceQuery = new URLSearchParams(useLocation().search);
  const editing = workspaceQuery.get("edit");
  const key: FormName | undefined =
    pathname === "/strategies" &&
    editing &&
    /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(editing)
      ? `strategy/${editing}`
      : pathname === "/backtest"
        ? workspaceQuery.get("view") === "studies" || workspaceQuery.has("strategy")
          ? "backtest"
          : "backtest-setup"
        : pathname === "/wfa" && !studyWalkForward(workspaceQuery)
          ? "walk-forward-setup"
          : pathname === "/paper"
          ? "paper"
          : undefined;
  const dirty = (Object.keys(forms) as FormName[]).filter(
    (name) => forms[name]?.dirty,
  );

  useEffect(() => {
    if (!dirty.length || !authenticated) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty.length, authenticated]);

  const receiveInputs = useEffectEvent((name: FormName, saved: Inputs) => {
    const local = forms[name];
    if (
      local?.dirty &&
      (local.version !== saved.version || local.base !== saved.base)
    ) {
      setConflict(name);
      inspect(saved);
    }
    if (!local?.dirty) setForms((prev) => ({ ...prev, [name]: saved }));
    if (name !== "wfa") {
      unavailable(undefined);
      load(name);
    }
  });

  useEffect(() => {
    if (!authenticated || !key) return;
    let current = true;
    readInputs(key).then(
      (saved) => {
        if (!current) return;
        receiveInputs(key, saved);
      },
      () => {
        if (current) unavailable(key);
      },
    );
    return () => {
      current = false;
      load("");
    };
  }, [key, authenticated, revision]);

  const research = pathname === "/backtest" || (pathname === "/wfa" && studyWalkForward(workspaceQuery));
  const [missingWfa, setMissingWfa] = useState(false);
  useEffect(() => {
    if (!authenticated || !research) return;
    let active = true;
    readInputs("wfa").then(
      (r) => {
        if (active) {
          receiveInputs("wfa", r);
          setMissingWfa(false);
        }
      },
      () => {
        if (active) setMissingWfa(true);
      },
    );
    return () => {
      active = false;
    };
  }, [authenticated, research, revision]);
  async function latest(name: FormName) {
    const stamp = epoch.current;
    const local = forms[name];
    report("");
    wait(true);
    try {
      const current = await readInputs(name);
      problem(undefined);
      inspect(undefined);
      if (stamp !== epoch.current) return;
      setForms((prev) =>
        prev[name] === local ? { ...prev, [name]: current } : prev,
      );

      setConflict(undefined);
      ask(false);
      report("");
      if (key === name) {
        load("");
        reload((v) => v + 1);
      }
    } catch (err) {
      if (stamp === epoch.current) report((err as Error).message);
    } finally {
      wait(false);
    }
  }

  async function discard(name: FormName) {
    const local = forms[name];
    if (
      !local ||
      saving ||
      !window.confirm(
        "Remove this saved " +
          name +
          " draft and its unsaved edits? Other work and finalized records stay intact.",
      )
    )
      return;
    const stamp = epoch.current;
    wait(true);
    try {
      await saveInputs(name, { ...local, request: crypto.randomUUID() }, true);
      if (stamp !== epoch.current) return;
      setForms((prev) => ({ ...prev, [name]: undefined }));
      if (key === name) load("");
      setConflict(undefined);
      problem(undefined);
      report("");
      reload((n) => n + 1);
    } catch {
      report("Could not discard. Check the latest saved version first.");
    } finally {
      wait(false);
    }
  }

  const eligible = dirty.some((name) => name !== "paper");
  const autosave = useEffectEvent(() => void end(true, false, true));
  useEffect(() => {
    if (!authenticated || saving || confirm || conflict || failed || !eligible)
      return;
    const timer = setTimeout(autosave, 1200);
    return () => clearTimeout(timer);
  }, [authenticated, saving, confirm, conflict, failed, forms, eligible]);
  async function end(save: boolean, logout = true, automatic = false) {
    if (saving) return;
    const stamp = epoch.current;
    let target: FormName | undefined;
    notify("");
    wait(true);
    report("");
    try {
      if (save)
        for (const name of dirty) {
          if (automatic && name === "paper") continue;
          target = name;
          const form = forms[name]!;
          const { values } = form;
          const saved = await saveInputs(name, form);
          if (stamp !== epoch.current) return;
          setConflict((c) => (c === name ? undefined : c));
          setForms((prev) => ({
            ...prev,
            [name]:
              prev[name]?.values === values
                ? {
                    values,
                    base: form.base,
                    revision: form.revision,
                    current: form.current,
                    version: saved.version,
                    saved: saved.saved,
                  }
                : {
                    ...prev[name]!,
                    version: saved.version,
                    saved: saved.saved,
                  },
          }));
        }
      problem(undefined);
      inspect(undefined);
      if (stamp !== epoch.current) return;
      if (logout) await session.logout();
      else if (!automatic)
        notify("Inputs saved. Drafts do not start activities.");
    } catch (err) {
      if (stamp !== epoch.current) return;
      if ((err as { status?: number }).status === 409) {
        setConflict(target);
        if (target)
          try {
            const current = await readInputs(target);
            if (stamp === epoch.current) inspect(current);
          } catch {
            /* local edits remain */
          }
        ask(false);
        report("");
        return;
      }
      problem(target);
      report(
        (target === "paper" ? "" : "Draft not saved. ") +
          (err as Error).message,
      );
    } finally {
      wait(false);
    }
  }

  // Only explicitly known route components can mount. Login never consumes a
  // redirect URL, history state, or an execution request.
  return (
    <SessionContext.Provider
      value={{
        owner: session.owner,
        saving,
        save: () => void end(true, false),
        login: session.login,
        warning: session.warning,
        forms,
        logout: () => {
          report("");
          ask(true);
        },
        passwordChanged: session.passwordChanged,
        edit: (name, values) => {
          notify("");
          setForms((prev) => ({
            ...prev,
            [name]: {
              ...prev[name],
              version: prev[name]?.version ?? 0,
              values,
              dirty: true,
              request: crypto.randomUUID(),
            },
          }));
        },
        reload: latest,
      }}
    >
      {session.unconfirmed && (
        <div role="alert" className="notice">
          {saving ? (
            "Confirming logout…"
          ) : (
            <>
              Logout unconfirmed. Private information is hidden. Check your
              connection.
              <button onClick={() => end(false)}>Retry logout</button>
            </>
          )}
        </div>
      )}
      {authenticated && startup.warning && (
        <div className="notice" role="status">
          {startup.warning}
          <button onClick={startup.dismiss}>Dismiss</button>
        </div>
      )}
      {authenticated && research && missingWfa && (
        <div className="notice" role="alert">
          WFA draft unavailable. Selection locked.
          <button onClick={() => reload((n) => n + 1)}>Retry WFA draft</button>
        </div>
      )}
      {authenticated &&
        research &&
        (["backtest", "wfa"] as const).map((name) => {
          const form = forms[name];
          if (
            !form ||
            (!form.saved && !form.dirty) ||
            (name === "backtest" && key !== name)
          )
            return null;
          return (
            <div key={name} className="notice" role="status">
              {name === "wfa" ? "WFA" : "Backtesting"} ·{" "}
              {form.dirty
                ? saving
                  ? "Saving draft…"
                  : failed === name || conflict === name
                    ? "Draft not saved"
                    : "Unsaved changes"
                : "Draft saved"}
              {form.saved ? " · " + savedAt(form.saved) : ""}
              {form.dirty && (
                <button
                  disabled={saving}
                  onClick={() => void end(true, false, true)}
                >
                  Save Draft
                </button>
              )}
              {!!form.saved && (
                <button disabled={saving} onClick={() => discard(name)}>
                  Discard {name} draft
                </button>
              )}
            </div>
          );
        })}
      {authenticated && savedMessage && (
        <div className="notice" role="status">
          {savedMessage}
          <button onClick={() => notify("")}>Dismiss</button>
        </div>
      )}
      {authenticated && conflict && (
        <div className="notice" role="alert">
          Saved {conflict} inputs changed elsewhere. Your edits are still here.
          {remote && (
            <details>
              <summary>
                Review changes {remote.saved ? savedAt(remote.saved) : ""}
              </summary>
              {Object.keys({ ...remote.values, ...forms[conflict]?.values })
                .filter((k) => remote.values[k] !== forms[conflict]?.values[k])
                .map((k) => (
                  <p key={k} className="wrap-anywhere">
                    {k} · Here {forms[conflict]?.values[k] || "empty"} · Saved{" "}
                    {remote.values[k] || "empty"}
                  </p>
                ))}
            </details>
          )}
          <button
            onClick={() => {
              problem(conflict);
              setConflict(undefined);
            }}
          >
            Keep editing
          </button>
          <button
            disabled={saving}
            onClick={() => {
              if (
                window.confirm(
                  "Discard your local edits and load the latest saved inputs?",
                )
              )
                void latest(conflict);
            }}
          >
            Load latest
          </button>
        </div>
      )}
      {authenticated && !confirm && error && (
        <div role="alert" className="notice">
          {error}
          <button onClick={() => report("")}>Dismiss</button>
        </div>
      )}
      {authenticated && missing && key === missing && (
        <div className="notice" role="alert">
          Saved inputs unavailable. Configuration is locked until inputs load.
          <button
            onClick={() => {
              unavailable(undefined);
              reload((n) => n + 1);
            }}
          >
            Retry inputs
          </button>
        </div>
      )}
      <Navigation.Provider value={navigation}>
        <Monitor enabled={authenticated}>
          <Routes>
            <Route path="/" element={<HomePage />} />
            {Object.entries(privatePages).map(([path, page]) => (
              <Route
                key={path}
                caseSensitive
                path={path}
                element={
                  !authenticated ? (
                    <HomePage />
                  ) : key && ready !== key ? (
                    missing === key &&
                    (key.startsWith("strategy/") || key === "backtest-setup" || key === "walk-forward-setup") ? (
                      <AppLayout>
                        <button onClick={() => reload((n) => n + 1)}>
                          {key === "backtest-setup"
                            ? "Retry loading Backtesting draft"
                            : key === "walk-forward-setup"
                              ? "Retry loading Walk-Forward draft"
                              : "Retry loading strategy"}
                        </button>
                      </AppLayout>
                    ) : missing === key ? (
                      key === "backtest" ? (
                        <Suspense
                          fallback={<AppLayout>Loading Backtesting…</AppLayout>}
                        >
                          <BacktestPage key="locked" locked />
                        </Suspense>
                      ) : (
                        <PaperTradingPage key="locked" locked />
                      )
                    ) : (
                      <AppLayout>
                        <p className="p-6" role="status">
                          Loading current workspace…
                        </p>
                      </AppLayout>
                    )
                  ) : (
                    page
                  )
                }
              />
            ))}
            <Route
              path="*"
              element={
                <AppLayout>
                  <main className="account">
                    <h1>Page unavailable</h1>Check the address or{" "}
                    <Link className="diagnostic-link" to="/">
                      return to the Dashboard
                    </Link>
                    .
                  </main>
                </AppLayout>
              }
            />
          </Routes>
        </Monitor>
      </Navigation.Provider>
      {!session.checking &&
        (session.prompt ||
          (!authenticated && protectedRoute && !session.unconfirmed)) && (
          <Login
            reason={session.reason}
            success={session.success}
            close={() => {
              session.dismiss();
              if (!authenticated) {
                if (dirty.length) navigate("/", { replace: true });
                else reset();
              }
            }}
          />
        )}
      {authenticated && confirm && (
        <Dialog title="Log out?" busy={saving} close={() => ask(false)}>
          <p>
            {pathname === "/account" &&
              "Password fields cannot be saved and will be cleared. "}
            Backtests, WFA, Paper Trading and other server activities continue.
            Broker connections stay independent.
          </p>
          {!!dirty.length && (
            <p>
              Unsaved inputs in {dirty.join(", ")}. Save unfinished work for
              your next login or discard only unsaved edits. Confirmed drafts
              remain saved.
            </p>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="actions">
            <button
              disabled={saving}
              onClick={() => {
                ask(false);
                report("");
              }}
            >
              Stay
            </button>
            <button disabled={saving} onClick={() => end(false)}>
              {dirty.length ? "Discard and log out" : "Confirm logout"}
            </button>
            {!!dirty.length && (
              <button
                className="primary"
                disabled={saving}
                onClick={() => end(true)}
              >
                Save and log out
              </button>
            )}
          </div>
        </Dialog>
      )}
    </SessionContext.Provider>
  );
}
