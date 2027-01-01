import { useState } from "react";
import { usePopover } from "@/app/usePopover";
import { matches, profit, runAt, tested, title, type Row } from "./results";
import { counts } from "./runs";

type Props = {
  rows?: Row[];
  selected: string;
  /** What is on screen, when it is one stock of a run and so not in the list itself. */
  stock?: Row;
  choose: (id: string) => void;
  all: (query: string) => void;
};

/** Names the result on screen and switches to another one. */
export function ResultPicker({ rows = [], selected, stock, choose, all }: Props) {
  const { open, show, box } = usePopover();
  const [query, search] = useState("");
  const chosen = rows.find((r) => r.evidence_id === selected) ?? stock;
  const found = rows.filter((r) => matches(r, query.trim())).slice(0, 8);
  return (
    <div className="popover result-picker" ref={box}>
      <button
        className="result-box"
        aria-label="Chosen result"
        aria-expanded={open}
        onClick={() => {
          search("");
          show(!open);
        }}
      >
        <b>{chosen ? title(chosen) : selected ? "Saved result" : "No result yet"} ▾</b>
        {chosen && (
          <span>
            {tested(chosen)} · run {runAt(chosen)}
            {chosen === rows[0] && " · Latest"}
          </span>
        )}
      </button>
      {open && (
        <div className="popover-panel result-list">
          <input
            type="search"
            aria-label="Search results"
            maxLength={128}
            placeholder="Search strategy, stock or date"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
          <ul>
            {found.map((row) => (
              <li key={row.evidence_id}>
                <button
                  aria-current={row.evidence_id === selected}
                  onClick={() => {
                    show(false);
                    choose(row.evidence_id);
                  }}
                >
                  <span>
                    {title(row)}
                    {row === rows[0] && " · Latest"}
                    {row.group && <small>{counts(row.group.run)}</small>}
                    <small>
                      {tested(row)} · run {runAt(row)}
                      {row.summary?.incomplete_candles && " · Incomplete candle coverage"}
                    </small>
                  </span>
                  <span>{profit(row)}</span>
                </button>
              </li>
            ))}
          </ul>
          {!found.length && <p>No match.</p>}
          <button
            className="see-all"
            onClick={() => {
              show(false);
              all(query);
            }}
          >
            See all {rows.length} in Past Results
          </button>
        </div>
      )}
    </div>
  );
}
