import { useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import type { Listing } from "./MarketSearch";
import { rankListings } from "@/lib/marketSearch";

const pageSize = 12;

export function CatalogueChoice({
  label,
  value,
  selected,
  items,
  choose,
}: {
  label: string;
  value?: string;
  selected?: Listing;
  items: Listing[];
  choose: (id: string | undefined) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [open, show] = useState(false);
  const [query, search] = useState("");
  const [limit, setLimit] = useState(pageSize);
  const [active, highlight] = useState(-1);
  const matches = useMemo(() => {
    const unique = new Map<string, Listing>();
    for (const row of rankListings(items, query)) {
      if (!unique.has(row.id)) unique.set(row.id, row);
    }
    return [...unique.values()];
  }, [items, query]);
  const visible = matches.slice(0, limit);
  const expanded = open && visible.length > 0;
  const displayed = selected
    ? [selected.symbol, selected.exchange + " " + selected.kind].join(" · ")
    : value ?? "";

  function close() {
    show(false);
    search("");
    highlight(-1);
    setLimit(pageSize);
  }

  function select(next: string | undefined) {
    input.current?.focus();
    close();
    choose(next);
  }

  function keyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape" && open) {
      event.preventDefault();
      event.stopPropagation();
      close();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      show(true);
      if (!visible.length) return;
      const next =
        event.key === "ArrowDown"
          ? Math.min(active + 1, visible.length - 1)
          : active < 0
            ? visible.length - 1
            : Math.max(active - 1, 0);
      highlight(next);
      list.current?.children[next]?.scrollIntoView?.({ block: "nearest" });
    } else if (event.key === "Enter" && open) {
      event.preventDefault();
      if (visible[active]) select(visible[active].id);
    }
  }

  return (
    <div
      className="catalogue-choice"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) close();
      }}
    >
      <label htmlFor={id}>{label}</label>
      <div className="catalogue-choice-input">
        <input
          id={id}
          ref={input}
          role="combobox"
          autoComplete="off"
          aria-autocomplete="list"
          aria-expanded={expanded}
          aria-controls={expanded ? id + "-choices" : undefined}
          aria-activedescendant={
            expanded && visible[active] ? id + "-" + active : undefined
          }
          placeholder="Search by name or symbol"
          value={open ? query : displayed}
          onFocus={() => show(true)}
          onClick={() => show(true)}
          onChange={(event) => {
            show(true);
            search(event.target.value);
            highlight(-1);
            setLimit(pageSize);
          }}
          onKeyDown={keyDown}
        />
        {value && (
          <button
            type="button"
            aria-label={"Clear " + label.toLowerCase()}
            onClick={() => select(undefined)}
          >
            Clear
          </button>
        )}
      </div>
      {open && items.length > 0 && (
        <p role="status">
          {matches.length
            ? matches.length + " matching instruments"
            : "No matching instruments."}
        </p>
      )}
      {expanded && (
        <>
          <ul
            id={id + "-choices"}
            ref={list}
            role="listbox"
            aria-label={label + " suggestions"}
          >
            {visible.map((item, i) => (
              <li
                id={id + "-" + i}
                role="option"
                aria-selected={active === i}
                key={item.id}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => select(item.id)}
              >
                <strong>
                  {item.symbol} · {item.exchange} {item.kind}
                </strong>
                <span>
                  {[item.name, item.expiry, item.side, item.strike]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </li>
            ))}
          </ul>
          {matches.length > limit && (
            <button type="button" onClick={() => setLimit(limit + pageSize)}>
              Show more
            </button>
          )}
        </>
      )}
    </div>
  );
}
