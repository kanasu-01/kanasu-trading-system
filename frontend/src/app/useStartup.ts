import { useEffect, useRef, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { titles } from "./navigation";
import { read, write } from "./workspace";

export type Startup = { mode?: "last" | "custom" | "default"; page?: string };
type Workspace = { page?: string; attempt?: string; evidence?: string };

export function destination(start: Startup, last: Workspace) {
  const item: Workspace =
    start.mode === "last"
      ? last
      : start.mode === "custom"
        ? start
        : { page: "/" };
  const path = item.page ?? "/";
  if (!Object.hasOwn(titles, path)) return null;
  const query = new URLSearchParams();
  if (path === "/wfa" && item.attempt) query.set("attempt", item.attempt);
  if ((path === "/backtest" || path === "/replay") && item.evidence)
    query.set("evidence", item.evidence);
  return path + (query.size ? "?" + query : "");
}

export function useStartup(active: boolean) {
  const { pathname, search, key } = useLocation();
  const navigate = useNavigate();
  const first = useRef(key);
  const attempted = useRef(false);
  const [warning, report] = useState("");
  useEffect(() => {
    if (!active) return;
    let current = true;
    async function restore() {
      if (!Object.hasOwn(titles, pathname)) return;
      const opening =
        first.current === key &&
        !attempted.current &&
        pathname === "/" &&
        !search;
      try {
        const last = await read<Workspace>("location");
        if (opening) {
          const config = await read<Startup>("startup");
          if (!current) return;
          attempted.current = true;
          const target = destination(config.values, last.values);
          if (!target) {
            report(
              "Preferred workspace unavailable. Showing the Dashboard. Your preference is unchanged.",
            );
            return;
          }
          if (target !== "/") {
            navigate(target, { replace: true });
            return;
          }
        }
        if (!current) return;
        attempted.current = true;
        const params = new URLSearchParams(search);
        const item: Workspace = { page: pathname };
        const evidence = params.get("evidence");
        if (
          (pathname === "/backtest" || pathname === "/replay") &&
          evidence &&
          /^[\w.:+-]{1,180}$/.test(evidence)
        )
          item.evidence = evidence;
        const attempt = params.get("attempt");
        if (pathname === "/wfa" && attempt && /^[a-f0-9-]{36}$/i.test(attempt))
          item.attempt = attempt;
        if (
          destination({ mode: "last" }, last.values) !==
            destination({ mode: "last" }, item) ||
          !last.saved
        )
          await write("location", last.version, item);
      } catch (e) {
        if (current && opening) {
          attempted.current = true;
          report(
            "Startup choices unavailable. Showing the Dashboard. Your preference is unchanged.",
          );
        } else if (current && (e as { status?: number }).status !== 409)
          report("Last workspace could not be saved.");
      }
    }
    void restore();
    return () => {
      current = false;
    };
  }, [key, active, navigate, pathname, search]);
  return { warning, dismiss: () => report("") };
}
