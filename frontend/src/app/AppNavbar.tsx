import { useContext, useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { ChartNoAxesCombined } from "lucide-react";
import { System, system } from "@/diagnostics/system";
import { SessionContext } from "@/auth/session";

export function AppNavbar() {
  const { state } = useContext(System);
  const auth = useContext(SessionContext);
  const [theme, setTheme] = useState(
    () => localStorage.getItem("kanasu.theme") || "system",
  );
  useEffect(() => {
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
  return (
    <header className="topbar">
      <NavLink to="/" className="brand">
        <ChartNoAxesCombined aria-hidden />
        Kanasu
      </NavLink>
      <nav aria-label="Workspaces">
        <NavLink to="/">Dashboard</NavLink>
        <NavLink to="/backtest">Backtest</NavLink>
        <NavLink to="/replay">Replay</NavLink>
        <NavLink to="/paper">Paper Trading</NavLink>
        <NavLink to="/portfolio">Portfolio</NavLink>
      </nav>
      <div className="actions">
        <select
          aria-label="Theme"
          value={theme}
          onChange={(e) => setTheme(e.target.value)}
        >
          <option value="system">System</option>
          <option value="light">Light</option>
          <option value="dark">Dark</option>
        </select>
        {auth?.owner ? (
          <>
            <NavLink
              to={system}
              title="Settings · System & Services"
              aria-label={"Service status · " + state}
              className="condition"
              data-state={state}
            >
              <span className="service-label">Services · </span>
              {state}
            </NavLink>
            <NavLink to="/account">Account</NavLink>
            <button onClick={auth.logout}>Log out</button>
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
