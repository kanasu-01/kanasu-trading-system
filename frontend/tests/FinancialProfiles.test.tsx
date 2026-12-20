// @vitest-environment-options {"url":"https://localhost/"}
import { afterEach, it, expect, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import {
  FinancialProfiles,
  ProfileChoice,
} from "@/components/FinancialProfiles";
import { PaperOrders } from "@/components/Orders";
afterEach(() => vi.unstubAllGlobals());
it("saves a version with separate dated buy and sell charges", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ version: 0, values: {} }))
    .mockImplementation(async (_url, init) =>
      Response.json({ version: 1, values: JSON.parse(init.body).values }),
    );
  vi.stubGlobal("fetch", fetch);
  render(<FinancialProfiles />);
  fireEvent.click(screen.getByText("New research profile"));
  const name = screen.getByLabelText("Profile name");
  await vi.waitFor(() => expect(name).toBeEnabled());
  for (const [label, value] of [
    ["Profile name", "Morning"],
    ["Source or basis", "Example"],
    ["Rate or amount", "10"],
    ["Minimum ₹ (optional)", "5"],
    ["Effective from", "2026-01-01"],
  ]) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  }
  fireEvent.click(screen.getByText("Keep schedule and copy to opposite side"));
  fireEvent.click(screen.getByText("Save profile version"));
  expect(await screen.findByText(/Profile version saved/)).toBeVisible();
  const saved = JSON.parse(fetch.mock.calls[1][1].body);
  expect(saved.values.profiles[0].schedules[0].rules[0].minimum).toBe("5");
  expect(
    saved.values.profiles[0].schedules.map((s: { side: string }) => s.side),
  ).toEqual(["BUY", "SELL"]);
});
it("labels exploratory charges and permits explicit zero", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      Response.json({
        version: 1,
        values: {
          profiles: [{ name: "Trial", mode: "Estimated", schedules: [] }],
        },
      }),
    ),
  );
  const set = vi.fn();
  render(<ProfileChoice set={set} />);
  expect(await screen.findByText(/Trial · Estimated/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Transaction charges"), {
    target: { value: "1" },
  });
  expect(set).toHaveBeenCalledWith(expect.objectContaining({ mode: "Zero" }));
});
it("identifies the shared account, incomplete valuation and restrictions", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      Response.json({
        account: "shared",
        as_of: "2026",
        pending: [],
        valuation: ["Stale price"],
        restrictions: ["Daily loss"],
        limits: { drawdown: null },
        available: 89950,
        positions: [],
      }),
    ),
  );
  render(<PaperOrders />);
  fireEvent.click(screen.getByText("Refresh funds and risk"));
  fireEvent.click(await screen.findByText(/Simulated funds and risk/));
  expect(screen.getByText("Daily loss")).toBeVisible();
  expect(screen.getByText(/89,950/)).toBeVisible();
  expect(screen.getByText("Stale price")).toBeVisible();
});
