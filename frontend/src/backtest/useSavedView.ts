import { useCallback, useEffect, useRef, useState } from "react";
import { read, write } from "@/app/workspace";
import { firstView, type ListView } from "./results";

const name = "backtest-results";

/** Past Results search, filter and sort, kept with the owner's saved work (§9.12). */
export function useSavedView() {
  const [view, show] = useState(firstView);
  const latest = useRef(firstView);
  const changed = useRef(false);
  const version = useRef<number | undefined>(undefined);
  const waiting = useRef<ListView | undefined>(undefined);
  const saving = useRef(false);

  useEffect(() => {
    let current = true;
    read<ListView>(name).then(
      (saved) => {
        if (!current || changed.current) return;
        latest.current = { ...firstView, ...saved.values };
        show(latest.current);
      },
      () => {},
    );
    return () => {
      current = false;
    };
  }, []);

  // One save at a time, always finishing with the newest choice.
  const save = useCallback(async () => {
    if (saving.current) return;
    saving.current = true;
    while (waiting.current) {
      const values = waiting.current;
      waiting.current = undefined;
      // A second try picks up a newer version written by another tab.
      for (let attempt = 0; attempt < 2; attempt++) {
        try {
          version.current ??= (await read<ListView>(name)).version;
          version.current = (await write(name, version.current, values)).version;
          break;
        } catch {
          version.current = undefined; // Remembering the view must never block the screen.
        }
      }
    }
    saving.current = false;
  }, []);

  const change = useCallback(
    (next: ListView | ((current: ListView) => ListView)) => {
      latest.current = typeof next === "function" ? next(latest.current) : next;
      changed.current = true;
      waiting.current = latest.current;
      show(latest.current);
      void save();
    },
    [save],
  );

  return [view, change] as const;
}
