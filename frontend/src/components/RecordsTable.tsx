import { useDeferredValue, useMemo, useState } from "react";
import { Dialog } from "@/auth/Dialogs";
import { money, gain, rate, marketTime } from "@/lib/display";
import { toUnixSeconds } from "@/chart/utils/time";
import { formatFillPrice } from "@/chart/utils/price";

type Cell = number | string | null | undefined;
type Column<T> = {
  label: string;
  get: (row: T) => Cell;
  type?: "time" | "amount" | "change" | "percent" | "price";
  sum?: boolean;
};
type Props<T> = {
  name: string;
  dataset: string;
  rows: T[];
  columns: Column<T>[];
};
function display(value: Cell, type?: Column<unknown>["type"]) {
  if (value == null) return "N/A";
  if (type === "time") return marketTime(value);
  if (typeof value === "string") return value;
  if (!Number.isFinite(value)) return "N/A";
  switch (type) {
    case "change":
      return gain(value);
    case "amount":
      return money(value);
    case "percent":
      return rate(value);
    case "price":
      return formatFillPrice(value);
    default:
      return value.toLocaleString("en-IN");
  }
}
function quote(value: Cell) {
  const text = value == null ? "N/A" : String(value);
  const prefix =
    typeof value === "string" && /^\s*[=+@\-\t\r]/.test(text) ? "'" : "";
  return '"' + prefix + text.replaceAll('"', '""') + '"';
}
function download(name: string, data: Cell[][]) {
  const csv = data.map((row) => row.map(quote).join(",")).join("\r\n");
  const url = URL.createObjectURL(
    new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = name + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const pageSize = 25;
export function RecordsTable<T>({ name, dataset, rows, columns }: Props<T>) {
  const [search, find] = useState("");
  const [field, filter] = useState(-1);
  const query = useDeferredValue(search.trim().toLowerCase());
  const [order, sort] = useState({ index: -1, direction: 1 });
  const [page, go] = useState(0);
  const [inspected, inspect] = useState<number>();
  const matching = useMemo(() => {
    const indices = rows.map((_, i) => i);
    const found = query
      ? indices.filter((i) =>
          columns.some(({ get, type }, j) => {
            if (field !== -1 && field !== j) return false;
            const value = get(rows[i]);
            return (String(value ?? "") + " " + display(value, type))
              .toLowerCase()
              .includes(query);
          }),
        )
      : indices;
    const col = columns[order.index];
    if (!col) return found;
    const key = (i: number) => {
      const v = col.get(rows[i]);
      return col.type === "time" && typeof v === "string"
        ? toUnixSeconds(v)
        : v;
    };
    return found.sort((i, j) => {
      const a = key(i),
        b = key(j);
      if (a == null || b == null) return Number(a == null) - Number(b == null);
      return (
        order.direction *
        (typeof a === "number" && typeof b === "number"
          ? a - b
          : String(a).localeCompare(String(b)))
      );
    });
  }, [query, order, rows, columns, field]);
  const pages = Math.max(1, Math.ceil(matching.length / pageSize));
  const current = Math.min(page, pages - 1);
  const visible = matching.slice(current * pageSize, (current + 1) * pageSize);
  const scope =
    (columns[field]?.label ?? "All fields") +
    " · " +
    (query ? "contains " + query : "all rows") +
    " · " +
    matching.length +
    " of " +
    rows.length;
  function exportRows() {
    download(name, [
      ["Dataset", "Scope", ...columns.map((c) => c.label)],
      ...matching.map((i) => [
        dataset,
        scope,
        ...columns.map((c) => c.get(rows[i])),
      ]),
    ]);
  }
  return (
    <section aria-label={name} className="records">
      <div className="actions">
        <input
          type="search"
          placeholder="Search records"
          aria-label={"Search " + name}
          value={search}
          onChange={(e) => {
            find(e.target.value);
            go(0);
          }}
        />
        <select
          aria-label={"Filter " + name + " by"}
          value={field}
          onChange={(e) => {
            filter(Number(e.target.value));
            go(0);
          }}
        >
          <option value={-1}>All fields</option>
          {columns.map((c, i) => (
            <option key={c.label} value={i}>
              {c.label}
            </option>
          ))}
        </select>
        <button
          onClick={() => {
            find("");
            filter(-1);
            go(0);
            sort({ index: -1, direction: 1 });
          }}
        >
          Clear
        </button>
        <button
          disabled={!matching.length || query !== search.trim().toLowerCase()}
          onClick={exportRows}
        >
          Export matching CSV
        </button>
      </div>
      <p aria-live="polite">
        {matching.length} of {rows.length} records
        {!matching.length && " · No matches"}
      </p>
      {!!matching.length &&
        columns
          .filter((c) => c.sum)
          .map((c) => {
            let total = 0;
            for (const i of matching) {
              const n = c.get(rows[i]);
              if (typeof n !== "number" || !Number.isFinite(n)) {
                total = NaN;
                break;
              }
              total += n;
            }
            return (
              <span className="mr-4" key={c.label}>
                Matching {c.label} · {display(total, c.type)}
              </span>
            );
          })}
      <div
        className="max-h-96 overflow-auto"
        tabIndex={0}
        role="region"
        aria-label={name + " rows"}
      >
        <table>
          <thead>
            <tr>
              <th scope="col">Record</th>
              {columns.map((c, index) => (
                <th
                  scope="col"
                  key={c.label}
                  aria-sort={
                    index !== order.index
                      ? "none"
                      : order.direction === 1
                        ? "ascending"
                        : "descending"
                  }
                >
                  <button
                    onClick={() => {
                      sort({
                        index,
                        direction: index === order.index ? -order.direction : 1,
                      });
                      go(0);
                    }}
                  >
                    {c.label}{" "}
                    {index !== order.index
                      ? "↕"
                      : order.direction === 1
                        ? "↑"
                        : "↓"}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((i) => (
              <tr key={i}>
                <td>
                  <button onClick={() => inspect(i)}>Inspect {i + 1}</button>
                </td>
                {columns.map((c) => (
                  <td key={c.label}>{display(c.get(rows[i]), c.type)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="actions">
          <button disabled={!current} onClick={() => go(current - 1)}>
            Previous
          </button>
          Page {current + 1} of {pages}
          <button
            disabled={current >= pages - 1}
            onClick={() => go(current + 1)}
          >
            Next
          </button>
        </div>
      )}
      {inspected != null && rows[inspected] && (
        <Dialog
          title={name + " · " + (inspected + 1)}
          close={() => inspect(undefined)}
        >
          <p>{dataset}</p>
          <dl>
            {columns.map((c) => (
              <div key={c.label}>
                <dt>{c.label}</dt>
                <dd>{display(c.get(rows[inspected]), c.type)}</dd>
              </div>
            ))}
          </dl>
        </Dialog>
      )}
    </section>
  );
}
