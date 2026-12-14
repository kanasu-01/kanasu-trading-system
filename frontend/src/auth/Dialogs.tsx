import { useEffect, useRef, useState, type ReactNode } from "react";
import { Eye, EyeOff, X } from "lucide-react";
import { ApiRequestError } from "@/api/apiClient";
import { authRequest, type Owner } from "./session";

export function Dialog({
  title,
  close,
  children,
  busy,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  busy?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const modal = ref.current!;
    modal.showModal();
    modal.querySelector("input")?.focus();
    return () => modal.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby="dialog-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <div className="flex items-center justify-between gap-3">
        <h2 id="dialog-title">{title}</h2>
        <button aria-label="Close" disabled={busy} onClick={close}>
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  );
}

export function Password({
  name,
  label,
  current = false,
}: {
  name: string;
  label: string;
  current?: boolean;
}) {
  const [visible, show] = useState(false);
  return (
    <div>
      <label htmlFor={name}>{label}</label>
      <div className="relative">
        <input
          id={name}
          name={name}
          type={visible ? "text" : "password"}
          autoComplete={current ? "current-password" : "new-password"}
          required
        />
        <button
          type="button"
          className="absolute right-3 top-3"
          onClick={() => show(!visible)}
          aria-label={(visible ? "Hide " : "Show ") + label.toLowerCase()}
        >
          {visible ? <EyeOff size={19} /> : <Eye size={19} />}
        </button>
      </div>
    </div>
  );
}

export function Login({
  close,
  success,
  reason,
}: {
  close: () => void;
  success: (owner: Owner) => void;
  reason: string;
}) {
  const [error, report] = useState("");
  const [busy, pending] = useState(false);
  const submitting = useRef(false);
  const [until, setUntil] = useState(0);
  const [time, tick] = useState(Date.now);
  const wait = Math.ceil((until - time) / 1000);
  useEffect(() => {
    if (until <= time) return;
    const timeout = setTimeout(() => tick(Date.now()), 1000);
    return () => clearTimeout(timeout);
  }, [until, time]);
  return (
    <Dialog title="Log in to Kanasu" close={close} busy={busy}>
      <p>{reason || "Use your owner account to open private workspaces."}</p>
      {window.location.protocol === "https:" && (
        <form
          className="secure-form"
          method="post"
          onSubmit={async (e) => {
            e.preventDefault();
            if (submitting.current || wait > 0) return;
            submitting.current = true;
            pending(true);
            report("");
            const form = e.currentTarget;
            const fields = new FormData(form);
            try {
              const session = await authRequest(
                "login",
                Object.fromEntries(fields),
              );
              if (session.authenticated) success(session);
            } catch (err) {
              const field = form.elements.namedItem("password");
              if (field instanceof HTMLInputElement) field.value = "";
              if (err instanceof ApiRequestError && err.code === "restricted") {
                const now = Date.now();
                tick(now);
                setUntil(now + (err.retryAfter ?? 1) * 1000);
              } else
                report(
                  err instanceof ApiRequestError &&
                    [401, 403, 429].includes(err.status)
                    ? err.message
                    : "Could not confirm login. Check the connection and try again.",
                );
            } finally {
              submitting.current = false;
              pending(false);
            }
          }}
        >
          <label>
            Username
            <input
              required
              name="username"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
            />
          </label>
          <Password name="password" label="Password" current />
          {error && <p role="alert">{error}</p>}
          {wait > 0 && (
            <p role="status">Login restricted. Try again in {wait} seconds.</p>
          )}
          <div className="actions">
            <button type="button" onClick={close} disabled={busy}>
              Cancel
            </button>
            <button className="primary" disabled={busy || wait > 0}>
              {busy ? "Checking…" : "Log in"}
            </button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
