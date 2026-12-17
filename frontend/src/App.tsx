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
import { WfaPage } from "./pages/WfaPage";
import { BacktestPage } from "./pages/BacktestPage";
import { PaperTradingPage } from "./pages/PaperTradingPage";
import { PortfolioPage } from "./pages/PortfolioPage";
import { HomePage } from "./pages/HomePage";
import { Account } from "./auth/Account";
import { Login, Dialog } from "./auth/Dialogs";
import {
  SessionContext,
  type FormName,
  type Forms,
  type Inputs,
} from "./auth/session";
import { useSession } from "./auth/useSession";
import { apiRequest } from "./api/apiClient";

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

const privatePages = {
  "/market": (
    <Suspense fallback={<AppLayout>Loading Market Data…</AppLayout>}>
      <MarketPage />
    </Suspense>
  ),
  [system]: <SystemPage />,
  [logs]: <SystemPage showLogs />,
  "/backtest": <BacktestPage />,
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
  "/wfa": <WfaPage />,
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
  const protectedRoute = Object.hasOwn(privatePages, pathname);
  const key =
    pathname === "/backtest"
      ? "backtest"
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
    if (local?.dirty && local.version !== saved.version) setConflict(name);
    if (!local?.dirty) setForms((prev) => ({ ...prev, [name]: saved }));
    unavailable(undefined);
    load(name);
  });

  useEffect(() => {
    if (!authenticated || !key) return;
    let current = true;
    apiRequest<Inputs>(
      "/inputs/" + key,
      undefined,
      "Unable to load saved inputs.",
    ).then(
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

  async function latest(name: FormName) {
    const stamp = epoch.current;
    const local = forms[name];
    report("");
    wait(true);
    try {
      const current = await apiRequest<Inputs>(
        "/inputs/" + name,
        undefined,
        "Could not load latest inputs. Keep editing or try again.",
      );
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

  async function end(save: boolean, logout = true) {
    if (saving) return;
    const stamp = epoch.current;
    let target: FormName | undefined;
    notify("");
    wait(true);
    report("");
    try {
      if (save)
        for (const name of dirty) {
          target = name;
          const { values, version } = forms[name]!;
          const saved = await apiRequest<{ version: number }>(
            "/inputs/" + name,
            {
              method: "PUT",
              signal: AbortSignal.timeout(15000),
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ ...values, version }),
            },
            "Save failed. Your inputs are still here.",
          );
          if (stamp !== epoch.current) return;
          setConflict((c) => (c === name ? undefined : c));
          setForms((prev) => ({
            ...prev,
            [name]:
              prev[name]?.values === values
                ? { values, version: saved.version }
                : { ...prev[name]!, version: saved.version },
          }));
        }
      if (logout) await session.logout();
      else notify("Inputs saved. Any further edits are kept in this tab.");
    } catch (err) {
      if (stamp !== epoch.current) return;
      if ((err as { status?: number }).status === 409) {
        setConflict(target);
        ask(false);
        report("");
        return;
      }
      report((err as Error).message);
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
            [name]: { version: prev[name]?.version ?? 0, values, dirty: true },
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
      {authenticated && savedMessage && (
        <div className="notice" role="status">
          {savedMessage}
          <button onClick={() => notify("")}>Dismiss</button>
        </div>
      )}
      {authenticated && conflict && (
        <div className="notice" role="alert">
          Saved {conflict} inputs changed elsewhere. Your edits are still here.
          <button onClick={() => setConflict(undefined)}>Keep editing</button>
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
                    missing === key ? (
                      key === "backtest" ? (
                        <BacktestPage key="locked" locked />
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
              Unsaved inputs in {dirty.join(", ")}. Save them for your next
              login or discard your edits.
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
