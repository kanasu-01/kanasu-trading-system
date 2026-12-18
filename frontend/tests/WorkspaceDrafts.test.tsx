// @vitest-environment-options {"url":"https://localhost/"}
import { afterEach, it, expect, vi } from "vitest";
import { destination } from "@/app/useStartup";
import { readInputs, saveInputs, savedAt } from "@/app/workspace";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { SessionContext } from "@/auth/session";
import { ResearchActivities } from "@/components/ResearchActivities";
afterEach(() => vi.unstubAllGlobals());
it("limits startup to internal pages and appropriate records", () => {
  expect(destination({}, { page: "/paper" })).toBe("/");
  expect(
    destination(
      { mode: "last" },
      { page: "/backtest", evidence: "test-9", attempt: "wrong" },
    ),
  ).toBe("/backtest?evidence=test-9");
  expect(
    destination({ mode: "last" }, { page: "/wfa", attempt: "test-8" }),
  ).toBe("/wfa?attempt=test-8");
  expect(
    destination({ mode: "custom", page: "/market" }, { page: "/wfa" }),
  ).toBe("/market");
  expect(destination({ mode: "last" }, { page: "//example.org" })).toBeNull();
  expect(
    destination({ mode: "custom", page: "/api/backtest/run" }, {}),
  ).toBeNull();
  expect(savedAt(1800000000)).toContain("IST");
});
it("keeps incomplete values and a stable retry identity, with independent WFA selections", async () => {
  const fetch = vi
    .fn()
    .mockImplementation(() =>
      Promise.resolve(
        Response.json({
          version: 4,
          base: 0,
          values: { selections: { s: ["first"], b: ["other"] }, query: "NSE" },
        }),
      ),
    );
  vi.stubGlobal("fetch", fetch);
  const choices = await readInputs("wfa");
  expect(JSON.parse(choices.values.selections)).toEqual({
    s: ["first"],
    b: ["other"],
  });
  await saveInputs("wfa", choices);
  expect(JSON.parse(fetch.mock.calls[1][1].body).values.selections.s).toEqual([
    "first",
  ]);
  const inputs = {
    values: { initialCapital: "123." },
    version: 1,
    base: 3,
    request: crypto.randomUUID(),
  };
  await saveInputs("backtest", inputs);
  await saveInputs("backtest", inputs);
  expect(fetch.mock.calls[2][1].body).toEqual(fetch.mock.calls[3][1].body);
  expect(JSON.parse(fetch.mock.calls[2][1].body)).toEqual(inputs);
});
it("keeps invalid saved choices visible and prevents a partial WFA launch", async () => {
  const fetch = vi
    .fn()
    .mockImplementation(() =>
      Promise.resolve(
        Response.json({
          jobs: [
            {
              trial: "a",
              revision: "s",
              state: "SUCCEEDED",
              instrument: "ABC",
              id: "one",
              disposition: "done",
              progress: {},
            },
          ],
          activities: [],
          eligible: ["a"],
          registered_ready: true,
        }),
      ),
    );
  vi.stubGlobal("fetch", fetch);
  const edit = vi.fn();
  const context = {
    forms: {
      wfa: {
        version: 3,
        values: {
          query: "",
          selections: JSON.stringify({ s: ["a", "missing"] }),
        },
      },
    },
    edit,
  };
  render(
    <MemoryRouter>
      <SessionContext.Provider
        value={context as unknown as React.ContextType<typeof SessionContext>}
      >
        <ResearchActivities wfa submitted="" />
      </SessionContext.Provider>
    </MemoryRouter>,
  );
  expect(
    await screen.findByText(/WFA selection needs review/),
  ).toHaveTextContent("missing");
  expect(screen.getByText(/Start WFA/)).toBeDisabled();
  fireEvent.click(screen.getByText("Remove unavailable choices"));
  await waitFor(() =>
    expect(edit).toHaveBeenCalledWith("wfa", {
      query: "",
      selections: JSON.stringify({ s: ["a"] }),
    }),
  );
  expect(fetch.mock.calls.every(([url]) => url === "/api/activities")).toBe(
    true,
  );
});
