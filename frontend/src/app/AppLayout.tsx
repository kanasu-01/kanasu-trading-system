import { useContext, type ReactNode } from "react";
import { SessionContext, type FormName } from "@/auth/session";
import { AppNavbar } from "./AppNavbar";

export function AppLayout({ children }: { children: ReactNode }) {
  const auth = useContext(SessionContext);
  const dirty = Object.entries(auth?.forms || {}).filter(
    ([, entry]) => entry?.dirty,
  );
  return (
    <div className="flex h-dvh flex-col bg-slate-950 text-slate-200">
      <AppNavbar />
      {auth?.warning && (
        <div className="notice" role="alert">
          Your session expires within five minutes. Save your work or log in
          again.
          <button onClick={auth.login}>Log in again</button>
        </div>
      )}
      {auth?.owner && !!dirty.length && (
        <div className="notice">
          Unsaved inputs · Kept in this tab until logout
          {dirty.map(([key]) => (
            <button
              key={key}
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
      <div className="min-h-0 min-w-0 flex-1 overflow-auto">{children}</div>
    </div>
  );
}
