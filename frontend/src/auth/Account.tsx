import { useContext, useEffect, useState } from "react";
import { Dialog } from "./Dialogs";
import { marketTime as date } from "@/lib/display";
import { Link, useBlocker, useBeforeUnload } from "react-router-dom";
import { system } from "@/diagnostics/system";
import { apiRequest, ApiRequestError } from "@/api/apiClient";
import { AppLayout } from "@/app/AppLayout";
import { Password } from "./Dialogs";
import { authRequest, SessionContext } from "./session";

type Provider = {
  authentication: string;
  connected: boolean;
  last_update: string | null;
};

function Connection() {
  const [status, set] = useState<Provider>();
  const [busy, pending] = useState(false);
  const [error, report] = useState("");
  async function check(action = "") {
    pending(true);
    report("");
    try {
      set(
        await apiRequest<Provider>(
          "/provider" + action,
          {
            method: action ? "POST" : "GET",
          },
          "Unable to verify provider status.",
        ),
      );
    } catch (err) {
      report(
        (err as Error).message + " Displayed information may be outdated.",
      );
    } finally {
      pending(false);
    }
  }
  useEffect(() => {
    void check();
  }, []);
  return (
    <section>
      <h2>Angel One market data</h2>
      <p>Credentials are configured separately on the server.</p>
      <dl>
        <dt>Authentication</dt>
        <dd>{status?.authentication ?? "Unknown"}</dd>
        <dt>Market data connection</dt>
        <dd>
          {status
            ? status.connected
              ? "Connected"
              : "Disconnected"
            : "Unknown"}
        </dd>
        <dt>Last market update</dt>
        <dd>{status?.last_update ? date(status.last_update) : "Unknown"}</dd>
      </dl>
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button disabled={busy} onClick={() => check()}>
          Refresh
        </button>
        <button disabled={busy} onClick={() => check("/connect")}>
          Authenticate provider
        </button>
        <button
          disabled={
            busy ||
            !status ||
            (!status.connected && status.authentication !== "Authenticated")
          }
          onClick={() => {
            if (
              window.confirm(
                "Disconnect Angel One? This interrupts provider data for running activities.",
              )
            )
              void check("/disconnect");
          }}
        >
          Disconnect
        </button>
      </div>
    </section>
  );
}

function PasswordGuard() {
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      currentLocation.pathname !== nextLocation.pathname,
  );
  useBeforeUnload((e) => {
    e.preventDefault();
    e.returnValue = true;
  });
  if (blocker.state !== "blocked")
    return (
      <p role="status">
        Unsaved password fields · passwords cannot be saved as drafts.
      </p>
    );
  return (
    <Dialog title="Leave security settings?" close={blocker.reset}>
      <p>Password fields cannot be saved as drafts. Leaving will clear them.</p>
      <div className="actions">
        <button onClick={blocker.reset}>Stay on this page</button>
        <button onClick={blocker.proceed}>Discard and continue</button>
      </div>
    </Dialog>
  );
}
export function Account() {
  const auth = useContext(SessionContext)!;
  const owner = auth.owner!;
  const [error, report] = useState("");
  const [busy, pending] = useState(false);
  const [dirty, mark] = useState(false);
  return (
    <AppLayout>
      <main className="account">
        <h1>Account overview</h1>
        <Link className="diagnostic-link" to="/settings">
          Settings
        </Link>{" "}
        ·{" "}
        <Link className="diagnostic-link" to={system}>
          Settings · System &amp; Services
        </Link>
        <section>
          <h2>{owner.username}</h2>
          <p>Simulation only · No real market orders</p>
          <dl>
            <dt>Account</dt>
            <dd>
              {owner.account_type} · {owner.status}
            </dd>
            <dt>Authentication</dt>
            <dd>Username and password</dd>
            <dt>Last successful login</dt>
            <dd>{date(owner.last_login)}</dd>
            <dt>Password changed</dt>
            <dd>{date(owner.changed)}</dd>
            <dt>Inactivity limit · 7 days</dt>
            <dd>{date(owner.idle)}</dd>
            <dt>Maximum session · 30 days</dt>
            <dd>{date(owner.absolute)}</dd>
          </dl>
          <div className="actions">
            <button onClick={auth.logout}>Log out</button>
          </div>
        </section>
        <section>
          <h2>Security</h2>
          <p>
            Use at least 15 characters. Changing your password signs you out on
            every device. Running activities continue.
          </p>
          <form
            className="secure-form"
            method="post"
            onInput={(e) =>
              mark(
                ["current", "password", "confirmation"].some(
                  (name) => !!new FormData(e.currentTarget).get(name),
                ),
              )
            }
            onSubmit={async (e) => {
              e.preventDefault();
              if (busy) return;
              const form = e.currentTarget;
              const fields = new FormData(form);
              fields.delete("username");
              pending(true);
              report("");
              try {
                await authRequest("password", Object.fromEntries(fields));
                auth.passwordChanged();
              } catch (err) {
                report(
                  err instanceof ApiRequestError && err.status
                    ? err.message
                    : "Change unconfirmed. Check the connection and log in again.",
                );
              } finally {
                form.reset();
                mark(false);
                pending(false);
              }
            }}
          >
            <input
              type="text"
              hidden
              readOnly
              autoComplete="username"
              name="username"
              value={owner.username}
            />
            {dirty && <PasswordGuard />}
            <Password label="Current password" name="current" current />
            <Password label="New password" name="password" />
            <Password label="Confirm new password" name="confirmation" />
            {error && <p role="alert">{error}</p>}
            <button className="primary" disabled={busy}>
              Change password
            </button>
          </form>
        </section>
        <Connection />
      </main>
    </AppLayout>
  );
}
