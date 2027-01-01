import { count, drawdown, matches, profit, runAt, tested, title, type ListView, type Row } from "./results";
import { counts } from "./runs";

const size = 15;
const columns: { id: string; name: string; value: (row: Row) => string | number | null | undefined }[] = [
  { id: "name", name: "Strategy and stock", value: title },
  { id: "dates", name: "Tested dates", value: (r) => r.summary?.first },
  { id: "run", name: "Run at", value: (r) => Date.parse(r.created_at) },
  { id: "trades", name: "Trades", value: (r) => r.summary?.trades },
  { id: "drawdown", name: "Max drawdown", value: (r) => r.summary?.drawdown_pct },
  { id: "profit", name: "Profit", value: (r) => r.summary?.profit },
];

type Props = {
  rows: Row[];
  selected: string;
  view: ListView;
  change: (view: ListView) => void;
  open: (id: string) => void;
};

export function PastResults({ rows, selected, view, change, open }: Props) {
  const column = columns.find((c) => c.id === view.sort) ?? columns[2];
  // A remembered filter stays listed while the rows' figures are still loading.
  const strategies = [...new Set([view.strategy, ...rows.map((r) => r.summary?.strategy)].filter(Boolean))];
  const found = rows
    .filter((r) => matches(r, view.query.trim()))
    .filter((r) => !view.strategy || r.summary?.strategy === view.strategy)
    .sort((a, b) => {
      const x = column.value(a),
        y = column.value(b);
      // Unrecorded values stay at the end in both directions.
      if (x == null || y == null) return Number(x == null) - Number(y == null);
      const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
      return view.down ? -order : order;
    });
  const last = Math.max(0, Math.ceil(found.length / size) - 1);
  const page = Math.min(view.page, last);
  return (
    <section>
      <div className="past-filters">
        <input
          type="search"
          aria-label="Search past results"
          maxLength={128}
          placeholder="Search strategy, stock or date"
          value={view.query}
          onChange={(e) => change({ ...view, query: e.target.value, page: 0 })}
        />
        <select
          aria-label="Strategy"
          value={view.strategy}
          onChange={(e) => change({ ...view, strategy: e.target.value, page: 0 })}
        >
          <option value="">All strategies</option>
          {strategies.map((name) => (
            <option key={name} value={name!}>
              {name}
            </option>
          ))}
        </select>
      </div>
      <div className="past-table">
        <table>
          <thead>
            <tr>
              {columns.map((c) => (
                <th
                  key={c.id}
                  aria-sort={view.sort === c.id ? (view.down ? "descending" : "ascending") : "none"}
                >
                  <button
                    onClick={() =>
                      change({ ...view, sort: c.id, down: view.sort === c.id ? !view.down : c.id !== "name", page: 0 })
                    }
                  >
                    {c.name}
                    {view.sort === c.id && (view.down ? " ↓" : " ↑")}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {found.slice(page * size, (page + 1) * size).map((row) => (
              <tr key={row.evidence_id} aria-current={row.evidence_id === selected || undefined}>
                <td>
                  <button onClick={() => open(row.evidence_id)}>{title(row)}</button>
                  {row.group?.members && <small>{counts(row.group.run)}</small>}
                  {row.summary?.incomplete_candles && <small>Incomplete candle coverage</small>}
                </td>
                <td>{tested(row)}</td>
                <td>{runAt(row)}</td>
                <td>{count(row)}</td>
                <td>{drawdown(row)}</td>
                <td>{profit(row)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!found.length && <p>{rows.length ? "No match. Clear the search to see all results." : "No result yet."}</p>}
      <div className="past-pages">
        <button disabled={!page} onClick={() => change({ ...view, page: page - 1 })}>
          Previous
        </button>
        <span>
          {found.length} results · page {page + 1} of {last + 1}
        </span>
        <button disabled={page >= last} onClick={() => change({ ...view, page: page + 1 })}>
          Next
        </button>
      </div>
    </section>
  );
}
