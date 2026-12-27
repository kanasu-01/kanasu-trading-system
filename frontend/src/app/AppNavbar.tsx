import { useContext, useLayoutEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import {
  ChartNoAxesCombined,
  Menu,
  Settings,
  UserRound,
  LogIn,
  LogOut,
  Monitor,
  Moon,
  Sun,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from "lucide-react";
import { System } from "@/diagnostics/system";
import { SessionContext } from "@/auth/session";
import { destinations, Navigation } from "./navigation";
import { usePopover } from "./usePopover";

export type HeaderExtras = { center?: ReactNode; end?: ReactNode };

const themes = [
  { value: "system", name: "System", Icon: Monitor },
  { value: "light", name: "Light", Icon: Sun },
  { value: "dark", name: "Dark", Icon: Moon },
];

function ThemeMenu({ theme }: { theme: string }) {
  const { open, show, box } = usePopover();
  const current = themes.find((t) => t.value === theme) ?? themes[0];
  return (
    <div className="popover" ref={box}>
      <button
        className="icon"
        aria-label={"Theme: " + current.name}
        title={"Theme: " + current.name}
        aria-expanded={open}
        onClick={() => show(!open)}
      >
        <current.Icon size={19} aria-hidden />
      </button>
      {open && (
        <div className="popover-panel theme-list" role="group" aria-label="Theme">
          {themes.map(({ value, name, Icon }) => (
            <button
              key={value}
              aria-pressed={value === theme}
              onClick={() => {
                localStorage.setItem("kanasu.theme", value);
                window.dispatchEvent(new Event("kanasu:theme"));
                show(false);
              }}
            >
              <Icon size={19} aria-hidden />
              {name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function AppNavbar({ center, end, away }: HeaderExtras & { away?: boolean }) {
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
    <header
      className={"topbar" + (center || end ? " with-extras" : "") + (away ? " away" : "")}
    >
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
      {center && <div className="header-center">{center}</div>}
      <div className="actions">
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
              className="icon"
              aria-label="Log out"
              title="Log out"
              onClick={() => {
                closeMenu();
                auth.logout();
              }}
            >
              <LogOut size={19} aria-hidden />
            </button>
          </>
        ) : (
          <button className="icon" aria-label="Log in" title="Log in" onClick={auth?.login}>
            <LogIn size={19} aria-hidden />
          </button>
        )}
        <ThemeMenu theme={theme} />
        {end}
      </div>
    </header>
  );
}

export function Sidebar() {
  const { mode, setMode } = useContext(Navigation);
  const owner = useContext(SessionContext)?.owner;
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
          {items.filter(({ path }) => path !== "/control-panel" || owner).map(({ path, name, icon: Icon }) => (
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
