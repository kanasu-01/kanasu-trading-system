import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useEffectEvent,
  useState,
} from "react";
import {
  Routes,
  Route,
  Navigate,
  useLocation,
  useNavigate,
} from "react-router-dom";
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

const ReplayPage = lazy(() =>
  import("./pages/ReplayPage").then((module) => ({
    default: module.ReplayPage,
  })),
);

import { SystemPage } from "./diagnostics/Services";
import { Monitor } from "./diagnostics/Monitor";
import { system, logs } from "./diagnostics/system";

const privatePages = {
  [system]: <SystemPage />,
  [logs]: <SystemPage showLogs />,
  "/backtest": <BacktestPage />,
  "/replay": (
    <Suspense fallback={<p>Loading Replay…</p>}>
      <ReplayPage />
    </Suspense>
  ),
  "/paper": <PaperTradingPage />,
  "/portfolio": <PortfolioPage />,
  "/account": <Account />,
};

export default function App() {
  const pathname = useLocation().pathname.replace(/\/+$/, "") || "/";
  const navigate = useNavigate();
  const [forms, setForms] = useState<Forms>({});
  const [confirm, ask] = useState(false);
  const [saving, wait] = useState(false);
  const [error, report] = useState("");
  const [conflict, setConflict] = useState<FormName>();
  const [revision, reload] = useState(0);
  const [ready, load] = useState("");
  const reset = useCallback(() => {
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
        if (current)
          report("Saved inputs unavailable. Retry before continuing.");
      },
    );
    return () => {
      current = false;
      load("");
    };
  }, [key, authenticated, revision]);

  function latest(name: FormName) {
    setForms((prev) => ({ ...prev, [name]: undefined }));
    setConflict(undefined);
    ask(false);
    report("");
    load("");
    reload((v) => v + 1);
  }

  async function end(save: boolean) {
    wait(true);
    report("");
    try {
      if (save)
        for (const name of dirty) {
          const { values, version } = forms[name]!;
          const saved = await apiRequest<{ version: number }>(
            "/inputs/" + name,
            {
              method: "PUT",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ ...values, version }),
            },
            "Save failed. Your inputs are still here.",
          );
          setForms((prev) => ({
            ...prev,
            [name]: { values, version: saved.version },
          }));
        }
      await session.logout();
    } catch (err) {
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
        login: session.login,
        warning: session.warning,
        forms,
        logout: () => {
          report("");
          ask(true);
        },
        passwordChanged: session.passwordChanged,
        edit: (name, values) =>
          setForms((prev) => ({
            ...prev,
            [name]: { version: prev[name]?.version ?? 0, values, dirty: true },
          })),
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
      {authenticated && conflict && (
        <div className="notice" role="alert">
          Saved {conflict} inputs changed elsewhere. Your edits are still here.
          <button onClick={() => setConflict(undefined)}>Keep editing</button>
          <button onClick={() => latest(conflict)}>Load latest</button>
        </div>
      )}
      {authenticated && !confirm && error && (
        <div role="alert" className="notice">
          {error}
          <button
            onClick={() => {
              report("");
              reload((n) => n + 1);
            }}
          >
            Retry
          </button>
        </div>
      )}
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
                  <p className="p-6">Loading current workspace…</p>
                ) : (
                  page
                )
              }
            />
          ))}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Monitor>
      {!session.checking &&
        (session.prompt ||
          (!authenticated && protectedRoute && !session.unconfirmed)) && (
          <Login
            reason={session.reason}
            success={session.success}
            close={() => {
              session.dismiss();
              if (!authenticated) reset();
            }}
          />
        )}
      {authenticated && confirm && (
        <Dialog title="Log out?" busy={saving} close={() => ask(false)}>
          <p>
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
