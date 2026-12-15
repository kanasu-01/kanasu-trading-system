// @vitest-environment-options {"url":"https://localhost/"}
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import App from "@/App";
import { apiRequest } from "@/api/apiClient";
import { format, type Entry } from "@/diagnostics/records";
import { Logs } from "@/diagnostics/Logs";
import { logs, system } from "@/diagnostics/system";

afterEach(() => vi.unstubAllGlobals());
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
const entry = {
  id: 1,
  timestamp: 1234,
  code: "history_error",
  severity: "ERROR",
  module: "api",
  environment: "Backtesting",
  strategy: "sma_crossover",
  message: "History unavailable",
  password: crypto.randomUUID(),
  instrument: "=5+2",
};
it.each([system, logs])("protects direct navigation to %s", async (path) => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  const fetch = vi
    .fn()
    .mockImplementation(() => json({ authenticated: false }));
  vi.stubGlobal("fetch", fetch);
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  expect(await screen.findByRole("dialog")).toBeVisible();
  expect(screen.queryByText("Technical logs")).toBeNull();
  expect(fetch.mock.calls.every(([url]) => url === "/api/auth/session")).toBe(
    true,
  );
});

it("retries only a safe read after temporary failure", async () => {
  const fetch = vi
    .fn()
    .mockRejectedValueOnce(Error())
    .mockResolvedValueOnce(json({ active: false }));
  vi.stubGlobal("fetch", fetch);
  expect(
    await apiRequest("/paper-trading/status", undefined, "Unavailable"),
  ).toEqual({ active: false });
  expect(fetch).toHaveBeenCalledTimes(2);
  for (const path of [
    "/backtest/run",
    "/paper-trading/start",
    "/paper-trading/stop",
    "/provider/connect",
  ]) {
    fetch.mockReset().mockRejectedValue(Error());
    await expect(
      apiRequest(path, { method: "POST" }, "Unavailable"),
    ).rejects.toMatchObject({ code: "network_error" });
    expect(fetch).toHaveBeenCalledTimes(1);
  }
});
it("limits each export to technical fields and quotes spreadsheet formulas", () => {
  for (const kind of ["txt", "json", "csv", "copy"]) {
    const result = format([entry as unknown as Entry], kind);
    expect(result).toContain("history_error");
    expect(result).not.toContain(entry.password);
    if (kind === "csv") expect(result).toContain('"\'=5+2"');
  }
});
it("filters in UTC, copies only selected rows and preserves stale records", async () => {
  const copy = vi.fn();
  Object.defineProperty(navigator, "clipboard", {
    value: { writeText: copy },
    configurable: true,
  });
  const fetch = vi
    .fn()
    .mockImplementation(() =>
      json({
        records: [entry, { ...entry, id: 2, message: "Other event" }],
        incidents: [],
        debug: {},
        storage: { days: {}, coverage: [], free: 1, bytes: 2 },
      }),
    );
  vi.stubGlobal("fetch", fetch);
  render(
    <MemoryRouter initialEntries={[logs + "?strategy=sma_crossover"]}>
      <Logs />
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByLabelText("Select log 1"));
  fireEvent.click(screen.getByText("Copy Diagnostics"));
  await screen.findByText("Diagnostics copied.");
  expect(copy.mock.calls[0][0]).toContain("History unavailable");
  expect(copy.mock.calls[0][0]).not.toContain("Other event");
  expect(copy.mock.calls[0][0]).not.toContain(entry.password);
  expect(document.body.textContent).not.toContain(entry.password);
  fireEvent.change(screen.getByLabelText("Through (UTC)"), {
    target: { value: "2026-01-01" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Search" }));
  await screen.findByLabelText("Select log 2");
  expect(JSON.parse(fetch.mock.calls.at(-1)![1].body)).toMatchObject({
    strategy: "sma_crossover",
    end: Date.parse("2026-01-02") / 1000,
  });
  fetch.mockRejectedValueOnce(Error());
  fireEvent.click(screen.getByText("Refresh logs"));
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent("outdated"),
  );
  expect(screen.getByLabelText("Select log 2")).toBeInTheDocument();
});
