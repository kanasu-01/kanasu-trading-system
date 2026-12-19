// @vitest-environment-options {"url":"https://localhost/"}
import { useState } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { readInputs, saveInputs } from "@/app/workspace";
import { Expression, Rows } from "@/strategies/Fields";
import { Names, type Expr } from "@/strategies/model";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("keeps named inputs and earlier candle references in a nested group", () => {
  const expr: Expr = {
    op: "Any",
    args: [
      {
        op: "crosses above",
        args: [
          { op: "close" },
          {
            op: "indicator",
            study: { name: "EMA", params: [{ parameter: "Trend" }] },
            offset: 1,
          },
        ],
      },
    ],
  };
  const set = vi.fn();
  render(
    <Names.Provider value={["Trend"]}>
      <Expression label="Long entry" condition x={expr} set={set} />
    </Names.Provider>,
  );
  expect(
    screen.getByRole("combobox", { name: "Periods parameter" }),
  ).toHaveValue("Trend");
  expect(
    screen.getAllByRole("spinbutton", { name: "Candles ago" })[1],
  ).toHaveValue(1);
  fireEvent.click(screen.getByRole("button", { name: "Add condition" }));
  expect(set).toHaveBeenCalledWith({
    op: "Any",
    args: [...expr.args!, { op: "" }],
  });
});

it("reorders conditions without changing the allocation in either row", () => {
  function List() {
    const [items, set] = useState(["4%", "2%"]);
    return (
      <Rows items={items} set={set} label="size" create={() => ""}>
        {(v) => <span>{v}</span>}
      </Rows>
    );
  }
  render(<List />);
  fireEvent.click(screen.getAllByRole("button", { name: "Move up" })[1]);
  expect(screen.getAllByRole("group")[0]).toHaveTextContent("2%");
  expect(screen.getAllByRole("group")[1]).toHaveTextContent("4%");
});

it("binds draft autosave to its original strategy and version", async () => {
  const values = {
    name: "Unfinished",
    rules: { long: { entry: { op: "All" } } },
    parameters: [],
  };
  const fetch = vi
    .fn()
    .mockImplementation(() =>
      Promise.resolve(Response.json({ values, version: 4, base: 3 })),
    );
  vi.stubGlobal("fetch", fetch);
  const key = `strategy/${crypto.randomUUID()}` as const;
  const form = await readInputs(key);
  const request = crypto.randomUUID();
  await saveInputs(key, { ...form, request });
  expect(fetch.mock.calls[1][0]).toBe("/api/workspace/" + key);
  expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({
    version: 4,
    base: 3,
    request,
    values,
  });
});

it("preserves exact activity overrides without converting zero into a missing value", async () => {
  const values = { selectedStrategy: "example:3", overrides: { offset: "0" } };
  const fetch = vi
    .fn()
    .mockImplementation(() =>
      Promise.resolve(Response.json({ version: 2, base: 0, values })),
    );
  vi.stubGlobal("fetch", fetch);
  const draft = await readInputs("backtest");
  await saveInputs("backtest", draft);
  expect(JSON.parse(fetch.mock.calls[1][1].body).values).toEqual(values);
});

it("keeps a measured zero distinct from missing performance when switching sources", async () => {
  const { MemoryRouter } = await import("react-router-dom");
  const { Library } = await import("@/strategies/Library");
  const records = ["Recorded", "Missing"].map((name, i) => ({
    id: String(i),
    version: 1,
    changed: 1,
    draft: null,
    incompatible: [],
    record: {
      name,
      category: "Test",
      state: "Current",
      sets: {},
      revisions: [
        {
          saved: 1,
          definition: { rules: { style: "Intraday" }, parameters: [] },
        },
      ],
    },
  }));
  const result = {
    id: "one",
    inputs: { strategy_params: { revision: 1 }, initial_capital: 1000 },
    summary: { account_return_pct: 0, completed_trade_count: 0 },
    values: {},
    state: "completed",
    evidence: "original",
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) =>
      Response.json(
        path === "/api/strategies"
          ? records
          : path.endsWith("/review")
            ? { issues: [], values: {}, summary: [] }
            : path.endsWith("0/history")
              ? [result]
              : [],
      ),
    ),
  );
  render(
    <MemoryRouter>
      <Library />
    </MemoryRouter>,
  );
  expect(await screen.findByText("Recorded")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Minimum Return %"), {
    target: { value: "0" },
  });
  expect(screen.queryByText("Missing")).toBeNull();
  expect(screen.getByText("Recorded")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Performance source"), {
    target: { value: "WFA" },
  });
  expect(screen.queryByText("Recorded")).toBeNull();
});

it("offers distinct lock and trailing choices and retains their activation", async () => {
  const { Section } = await import("@/strategies/Sections");
  const set = vi.fn();
  render(
    <Section
      d={{
        name: "Breakout",
        category: "",
        description: "",
        parameters: [],
        rules: {
          long: {
            protections: [
              {
                adjustments: [
                  {
                    basis: "Lock",
                    activation: 10,
                    amount: { op: "number", value: 0 },
                  },
                ],
              },
            ],
          },
        },
      }}
      section={4}
      set={set}
    />,
  );
  const input = screen.getByLabelText("Activate after favourable points");
  expect(input).toHaveValue(10);
  fireEvent.change(
    screen.getByLabelText("Trail from best price or lock points from entry"),
    { target: { value: "Points" } },
  );
  expect(
    set.mock.calls[0][0].rules.long.protections[0].adjustments[0],
  ).toMatchObject({ basis: "Points", activation: 10 });
});
