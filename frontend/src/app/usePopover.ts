import { useEffect, useRef, useState } from "react";

/** A small panel that closes on Escape or on a press outside it. */
export function usePopover<T extends HTMLElement = HTMLDivElement>() {
  const [open, show] = useState(false);
  const box = useRef<T>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (e: Event) => {
      if (!box.current?.contains(e.target as Node)) show(false);
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") show(false);
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  return { open, show, box };
}
