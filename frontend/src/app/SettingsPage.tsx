import { FinancialProfiles } from "@/components/FinancialProfiles";
import { useEffect, useState } from "react";
import { Link, useBlocker, useBeforeUnload } from "react-router-dom";
import { Dialog } from "@/auth/Dialogs";
import { AppLayout } from "./AppLayout";
import { titles } from "./navigation";
import { system, logs } from "@/diagnostics/system";
import { read, write, type Snapshot } from "./workspace";
import type { Startup } from "./useStartup";

export function SettingsPage() {
  const [saved, setSaved] = useState<Snapshot<Startup>>();
  const [choice, select] = useState<Startup>({});
  const [retry, reload] = useState(0);
  const [error, fail] = useState("");
  const [message, notify] = useState("");
  const [busy, wait] = useState(false);
  const [theme, apply] = useState(
    () => localStorage.getItem("kanasu.theme") || "system",
  );
  useEffect(() => {
    const refresh = () =>
      apply(localStorage.getItem("kanasu.theme") || "system");
    window.addEventListener("kanasu:theme", refresh);
    window.addEventListener("storage", refresh);
    let current = true;
    read<Startup>("startup").then(
      (r) => {
        if (current) {
          setSaved(r);
          select(r.values);
          fail("");
        }
      },
      () => {
        if (current) fail("Cannot verify startup settings. Retry to load.");
      },
    );
    return () => {
      current = false;
      window.removeEventListener("kanasu:theme", refresh);
      window.removeEventListener("storage", refresh);
    };
  }, [retry]);
  function changeTheme(value: string) {
    localStorage.setItem("kanasu.theme", value);
    window.dispatchEvent(new Event("kanasu:theme"));
  }
  const changed =
    !!saved &&
    ((saved.values.mode ?? "default") !== (choice.mode ?? "default") ||
      (saved.values.page ?? "/") !== (choice.page ?? "/"));
  const blocker = useBlocker(changed || busy);
  useBeforeUnload((e) => {
    if (changed || busy) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
  async function save(value: Startup, proceed?: () => void) {
    if (!saved || busy) return;
    fail("");
    wait(true);
    notify("");
    try {
      const result = await write("startup", saved.version, value);
      setSaved(result);
      proceed?.();
      select(result.values);
      notify("Saved for the next startup on your signed-in devices.");
    } catch (e) {
      fail(
        (e as { status: number }).status === 409
          ? "Changed elsewhere. Your choice is still here. Reload to compare before saving again."
          : "Save failed. Previous settings remain in effect.",
      );
    } finally {
      wait(false);
    }
  }
  const mode = choice.mode ?? "default";
  return (
    <AppLayout>
      {blocker.state === "blocked" && (
        <Dialog
          title="Leave startup settings?"
          close={blocker.reset}
          busy={busy}
        >
          <p>
            Saving applies this startup choice the next time you open Kanasu.
          </p>
          {error && <p role="alert">{error}</p>}
          <div className="actions">
            <button
              disabled={busy}
              onClick={() =>
                save({ mode, page: choice.page ?? "/" }, blocker.proceed)
              }
            >
              Save and continue
            </button>
            <button disabled={busy} onClick={blocker.proceed}>
              Discard and continue
            </button>
            <button disabled={busy} onClick={blocker.reset}>
              Stay on this page
            </button>
          </div>
        </Dialog>
      )}
      <main className="account">
        <h1>Settings</h1>
        <section>
          <h2>General</h2>
          <p>
            Choose where to start after signing in. Direct links still open the
            requested page. Reopening never runs an activity.
          </p>
          <fieldset disabled={!saved || busy}>
            <label>
              Startup Page
              <select
                value={mode}
                onChange={(e) => {
                  notify("");
                  select({
                    mode: e.target.value as Startup["mode"],
                    page: "/",
                  });
                }}
              >
                <option value="default">System Default · Dashboard</option>
                <option value="last">Restore Last Workspace</option>
                <option value="custom">Custom Startup Page</option>
              </select>
            </label>
            {mode === "custom" && (
              <label>
                Destination
                <select
                  value={choice.page}
                  onChange={(e) => {
                    notify("");
                    select({ ...choice, page: e.target.value });
                  }}
                >
                  {Object.entries(titles).map(([path, title]) => (
                    <option key={path} value={path}>
                      {title}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <div className="actions">
              <button
                className="primary"
                onClick={() => save({ mode, page: choice.page ?? "/" })}
              >
                Save startup page
              </button>
              <button
                onClick={() => {
                  if (
                    window.confirm(
                      "Restore Dashboard startup only? This keeps all saved work.",
                    )
                  )
                    void save({ mode: "default", page: "/" });
                }}
              >
                Reset General
              </button>
            </div>
          </fieldset>
          <p role="status">
            {busy
              ? "Saving…"
              : message ||
                (saved &&
                ((saved.values.mode ?? "default") !== mode ||
                  (saved.values.page ?? "/") !== (choice.page ?? "/"))
                  ? "Unsaved startup choice"
                  : "")}
          </p>
          {error && (
            <p role="alert">
              {error}{" "}
              <button
                onClick={() => {
                  if (
                    !saved ||
                    confirm(
                      "Discard the local choice and load current settings?",
                    )
                  ) {
                    setSaved(undefined);
                    reload((n) => n + 1);
                  }
                }}
              >
                Load current settings
              </button>
            </p>
          )}
        </section>
        <section>
          <h2>Appearance</h2>
          <p>Applies immediately on this device.</p>
          <label>
            Colour scheme
            <select value={theme} onChange={(e) => changeTheme(e.target.value)}>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
              <option value="system">System</option>
            </select>
          </label>
          <button onClick={() => changeTheme("system")}>
            Restore System appearance only
          </button>
        </section>
        <section>
          <h2>Resume work</h2>
          <p>
            Continue the latest confirmed draft in its workspace. Check
            selections before starting.
          </p>
          <div className="actions">
            <Link to="/backtest">Backtesting drafts</Link>
            <Link to="/wfa?view=studies">WFA drafts</Link>
          </div>
        </section>
        <section>
          <h2>Account and services</h2>
          <div className="actions">
            <Link to="/account">Account &amp; Security</Link>
            <Link to={system}>System &amp; Services</Link>
            <Link to={logs}>Logs &amp; Diagnostics</Link>
            <Link to="/market">Market Data</Link>
          </div>
        </section>
        <FinancialProfiles />
      </main>
    </AppLayout>
  );
}
