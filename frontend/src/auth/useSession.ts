import { useCallback, useEffect, useRef, useState } from "react";
import { authRequest, type Owner } from "./session";

const pending = "kanasu.logoutPending";
const signal = "kanasu.sessionEvent";

export function useSession(onLogout: () => void) {
  const [owner, setOwner] = useState<Owner | null>(null);
  const [checking, setChecking] = useState(true);
  const [reason, explain] = useState("");
  const [warning, warn] = useState(false);
  const [unconfirmed, setUnconfirmed] = useState(
    () => !!localStorage.getItem(pending),
  );
  const [prompt, show] = useState(false);
  const generation = useRef(0);
  const deadline = useRef(0);

  const active = !!owner;
  const accept = useCallback((account: Owner, login = false) => {
    deadline.current =
      Date.now() +
      (Math.min(account.idle, account.absolute) - account.now) * 1000;
    setOwner(account);
    warn(deadline.current - Date.now() <= 300000);
    setChecking(false);
    if (login) show(false);
    explain("");
  }, []);

  const lock = useCallback((message: string) => {
    generation.current++;
    setOwner(null);
    setChecking(false);
    warn(false);
    explain(message);
    show(true);
  }, []);

  const signedOut = useCallback(
    (uncertain: boolean) => {
      generation.current++;
      deadline.current = 0;
      setOwner(null);
      setChecking(false);
      warn(false);
      show(false);
      setUnconfirmed(uncertain);
      explain("");
      onLogout();
    },
    [onLogout],
  );

  const refresh = useCallback(
    async (action = "session") => {
      const stamp = generation.current;
      if (localStorage.getItem(pending)) {
        setChecking(false);
        return;
      }
      try {
        const current = await authRequest(action);
        if (stamp !== generation.current || localStorage.getItem(pending))
          return;
        if (current.authenticated)
          accept(current, !deadline.current || Date.now() >= deadline.current);
        else if (deadline.current)
          lock(
            "Session ended. Log in again to continue. Passwords are never restored.",
          );
        else setChecking(false);
      } catch {
        if (stamp === generation.current) {
          setChecking(false);
          if (!deadline.current || Date.now() >= deadline.current)
            lock(
              window.location.protocol !== "https:"
                ? "Open Kanasu using HTTPS before entering credentials."
                : "Could not verify your session. Check the connection and retry.",
            );
        }
      }
    },
    [accept, lock],
  );

  useEffect(() => {
    const reset = () => generation.current++;
    const initial = window.setTimeout(() => void refresh(), 0);
    const expire = () => {
      if (!localStorage.getItem(pending))
        lock(
          "Session ended. Log in again to continue. Check activity status before resubmitting. Credentials are never restored.",
        );
    };
    const shared = (event: StorageEvent) => {
      if (event.key !== signal) return;
      const action = event.newValue?.split("/")[0];
      if (action === "login") {
        setUnconfirmed(false);
        deadline.current = 0;
        void refresh();
      } else if (action === "changed") {
        lock("Password changed. Log in again.");
      } else signedOut(action === "pending");
    };
    // Keep a page restored from the back/forward cache invisible until a
    // fresh document validates its cookie and loads current server records.
    const hide = () => {
      document.documentElement.style.visibility = "hidden";
    };
    const restore = (event: PageTransitionEvent) => {
      if (event.persisted) window.location.reload();
    };
    window.addEventListener("kanasu:expired", expire);
    window.addEventListener("storage", shared);
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", restore);
    return () => {
      clearTimeout(initial);
      reset();
      window.removeEventListener("kanasu:expired", expire);
      window.removeEventListener("storage", shared);
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", restore);
    };
  }, [refresh, lock, signedOut]);

  useEffect(() => {
    if (!owner) return;
    const remaining = Math.max(0, deadline.current - Date.now());
    const alarm = setTimeout(() => warn(true), Math.max(0, remaining - 300000));
    const expiry = setTimeout(() => {
      lock(
        "Session expired. Log in again to restore your work. Credentials are never restored.",
      );
      void refresh(); // Another tab may have extended inactivity.
    }, remaining);
    const check = () => {
      if (Date.now() >= deadline.current) lock("Session ended. Log in again.");
      void refresh();
    };
    const poll = setInterval(check, 15000);
    window.addEventListener("focus", check);
    document.addEventListener("visibilitychange", check);
    return () => {
      clearTimeout(expiry);
      clearTimeout(alarm);
      clearInterval(poll);
      window.removeEventListener("focus", check);
      document.removeEventListener("visibilitychange", check);
    };
  }, [owner, lock, refresh]);

  useEffect(() => {
    if (!active) return;
    let lastWheel = 0;
    const interact = (event: Event) => {
      if (!event.isTrusted || document.hidden || Date.now() >= deadline.current)
        return;
      if (event instanceof KeyboardEvent && event.repeat) return;
      if (event.type === "wheel") {
        if (Date.now() - lastWheel < 1000) return;
        lastWheel = Date.now();
      }
      void refresh("interaction");
    };
    const types = ["pointerdown", "keydown", "wheel"];
    types.forEach((type) =>
      window.addEventListener(type, interact, { passive: true }),
    );
    return () => {
      types.forEach((type) => window.removeEventListener(type, interact));
    };
  }, [active, refresh]);

  const broadcast = (action: string) =>
    localStorage.setItem(signal, action + "/" + crypto.randomUUID());
  function success(account: Owner) {
    generation.current++;
    localStorage.removeItem(pending);
    setUnconfirmed(false);
    accept(account, true);
    broadcast("login");
  }
  async function logout() {
    localStorage.setItem(pending, "1");
    deadline.current = 0;
    signedOut(true);
    broadcast("pending");
    try {
      await authRequest("logout");
    } catch (err) {
      // A 401 also establishes that this cookie cannot access protected data.
      if ((err as { status?: number }).status !== 401) return;
    }
    localStorage.removeItem(pending);
    setUnconfirmed(false);
    broadcast("logout");
  }

  function passwordChanged() {
    lock("Password changed. Log in again.");
    broadcast("changed");
  }
  return {
    owner,
    checking,
    reason,
    warning,
    unconfirmed,
    prompt,
    success,
    logout,
    passwordChanged,
    login: () => show(true),
    dismiss: () => {
      if (!owner) deadline.current = 0;
      show(false);
      explain("");
    },
  };
}
