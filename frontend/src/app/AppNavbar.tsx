import { useContext, useLayoutEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import {
  ChartNoAxesCombined,
  Menu,
  Settings,
  UserRound,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from "lucide-react";
import { System } from "@/diagnostics/system";
import { SessionContext } from "@/auth/session";
import { destinations, Navigation } from "./navigation";

export function AppNavbar() {
  const { mode, setMode, narrow } = useContext(Navigation);
  const closeMenu = () => {
    if (narrow) setMode("hidden");
  };
  const { state } = useContext(System);
  const auth = useContext(SessionContext);
  const [theme, setTheme] = useState(
    () => localStorage.getItem("kanasu.theme") || "system",
  );
  useLayoutEffect(() => {
    localStorage.setItem("kanasu.theme", theme);
    const media = window.matchMedia?.("(prefers-color-scheme: dark)");
    const apply = () => {
      document.documentElement.dataset.theme =
        theme === "system" ? (media?.matches ? "dark" : "light") : theme;
    };
    apply();
    media?.addEventListener("change", apply);
    return () => media?.removeEventListener("change", apply);
  }, [theme]);
  useLayoutEffect(() => {
    const refresh = () =>
      setTheme(localStorage.getItem("kanasu.theme") || "system");
    window.addEventListener("kanasu:theme", refresh);
    window.addEventListener("storage", refresh);
    return () => {
      window.removeEventListener("kanasu:theme", refresh);
      window.removeEventListener("storage", refresh);
    };
  }, []);
  const hidden = mode === "hidden";
  return (
    <header className="topbar">
      <a className="skip" href="#workspace">
        Skip to workspace
      </a>
      <button
        className="icon"
        id="menu-button"
        aria-label={hidden ? "Open menu" : "Hide menu"}
        aria-expanded={!hidden}
        aria-controls="workspaces"
        onClick={() => {
          setMode(hidden ? "expanded" : "hidden");
          if (hidden)
            requestAnimationFrame(() =>
              document.querySelector<HTMLElement>("#workspaces a")?.focus(),
            );
        }}
      >
        <Menu />
      </button>
      <NavLink to="/" className="brand" onClick={closeMenu}>
        <ChartNoAxesCombined aria-hidden />
        Kanasu
      </NavLink>
      <div className="actions">
        <select
          aria-label="Theme"
          value={theme}
          onChange={(e) => {
            localStorage.setItem("kanasu.theme", e.target.value);
            window.dispatchEvent(new Event("kanasu:theme"));
          }}
        >
          <option value="system">System</option>
          <option value="light">Light</option>
          <option value="dark">Dark</option>
        </select>
        <NavLink
          to="/settings"
          onClick={closeMenu}
          title="Settings · System & Services"
          aria-label={
            auth?.owner
              ? "Service status · " + state + " · Settings"
              : "Settings and services"
          }
        >
          <Settings size={19} />
        </NavLink>
        {auth?.owner ? (
          <>
            <NavLink
              onClick={closeMenu}
              to="/account"
              aria-label="Account"
              title="Account"
            >
              <UserRound size={19} />
            </NavLink>
            <button
              onClick={() => {
                closeMenu();
                auth.logout();
              }}
            >
              Log out
            </button>
          </>
        ) : (
          <button className="primary" onClick={auth?.login}>
            Log in
          </button>
        )}
      </div>
    </header>
  );
}

export function Sidebar() {
  const { mode, setMode } = useContext(Navigation);
  const compact = mode === "compact";
  const hide = () => {
    setMode("hidden");
    document.getElementById("menu-button")?.focus();
  };
  const toggle = compact ? "Expand menu" : "Compact menu";
  return (
    <nav
      aria-label="Workspaces"
      id="workspaces"
      hidden={mode === "hidden"}
      data-mode={mode}
      onKeyDown={(e) => {
        if (e.key === "Escape") hide();
      }}
    >
      {destinations.map(({ group, items }) => (
        <div key={group} role="group" aria-label={group}>
          {!compact && <p className="eyebrow">{group}</p>}
          {items.map(({ path, name, icon: Icon }) => (
            <NavLink
              key={path}
              to={path}
              title={name}
              aria-label={name}
              onClick={() => {
                if (window.innerWidth < 680) hide();
              }}
            >
              <Icon size={19} aria-hidden />
              {!compact && name}
            </NavLink>
          ))}
        </div>
      ))}
      <button
        title={toggle}
        aria-label={toggle}
        onClick={() => setMode(compact ? "expanded" : "compact")}
      >
        {compact ? (
          <PanelLeftOpen size={19} />
        ) : (
          <>
            <PanelLeftClose size={19} />
            Compact menu
          </>
        )}
      </button>
      <button
        title="Hide navigation"
        aria-label="Hide navigation"
        onClick={hide}
      >
        <X size={19} />
        {!compact && "Hide menu"}
      </button>
    </nav>
  );
}
