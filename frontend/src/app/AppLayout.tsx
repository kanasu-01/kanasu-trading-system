import { useContext, type ReactNode } from "react";
import { SessionContext, type FormName } from "@/auth/session";
import { Navigation } from "./navigation";
import { StatusBar } from "./StatusBar";
import { AppNavbar, Sidebar } from "./AppNavbar";

export function AppLayout({ children }: { children: ReactNode }) {
  const { mode, narrow } = useContext(Navigation);
  const auth = useContext(SessionContext);
  const dirty = Object.entries(auth?.forms || {}).filter(
    ([, entry]) => entry?.dirty,
  );
  return (
    <div className="flex min-h-0 flex-1 flex-col bg-slate-950 text-slate-200">
      <AppNavbar />
      <div className="relative flex min-h-0 flex-1">
        <Sidebar />
        <div
          inert={narrow && mode !== "hidden"}
          className="flex min-w-0 flex-1 flex-col"
        >
          {auth?.warning && (
            <div className="notice" role="alert">
              Your session expires within five minutes. Save your work or log in
              again.
              <button onClick={auth.login}>Log in again</button>
            </div>
          )}
          {auth?.owner && !!dirty.length && (
            <div className="notice">
              Unsaved inputs · Stored in this tab until saved
              <button disabled={auth.saving} onClick={auth.save}>
                {auth.saving ? "Saving…" : "Save inputs"}
              </button>
              {dirty.map(([key]) => (
                <button
                  key={key}
                  disabled={auth.saving}
                  onClick={() => {
                    if (
                      window.confirm(
                        "Discard these edits and load the latest saved inputs?",
                      )
                    )
                      auth.reload(key as FormName);
                  }}
                >
                  Reload {key}
                </button>
              ))}
            </div>
          )}
          <div
            id="workspace"
            tabIndex={-1}
            className="min-h-0 min-w-0 flex-1 overflow-auto"
          >
            {children}
          </div>
        </div>
      </div>
      {auth?.owner && <StatusBar />}
    </div>
  );
}
