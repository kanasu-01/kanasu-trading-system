/** A CSV file the owner downloads. Text that a spreadsheet would run is quoted. */
type Cell = number | string | null | undefined;

function quote(value: Cell) {
  const text = value == null ? "N/A" : String(value);
  const prefix =
    typeof value === "string" && /^\s*[=+@\-\t\r]/.test(text) ? "'" : "";
  return '"' + prefix + text.replaceAll('"', '""') + '"';
}
export function download(name: string, data: Cell[][]) {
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
