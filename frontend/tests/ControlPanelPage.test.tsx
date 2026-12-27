import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { ControlPanelPage } from "@/pages/ControlPanelPage";

vi.mock("@/app/AppLayout", () => ({
  AppLayout: ({ children }: { children: ReactNode }) => children,
}));

afterEach(() => vi.unstubAllGlobals());

it("requires the selected earlier broker snapshot and shows the verification result", async () => {
  const requests: string[] = [];
  const digest = "a".repeat(64);
  const finished = "2026-12-20T10:00:00+05:30";
  const data = {
    latest: { started: finished, finished, issue: "Angel One download failed." },
    successful: { id: 1, digest, modified: finished, finished, nse: 2 },
    report: {
      date: "2026-12-18",
      path: String.raw`E:\KANASU\DATA\NseData\InstrumentMaster\2026\12\NSE_CM_security_18122026.csv.gz`,
      issue: null,
    },
    update: null,
    revision: 1,
    running: false,
    enabled: false,
    applied: null,
  };
  let verified = false;
  vi.stubGlobal("fetch", vi.fn(async (path: string, options: RequestInit) => {
    if (options.method === "POST") {
      requests.push(path);
      expect(path).toBe("/api/market/instrument-master/update?snapshot=" + digest);
      verified = true;
    }
    return Response.json(verified ? {
      ...data,
      revision: 2,
      applied: {
        finished, revision: 2, nse_date: data.report.date,
        added: 1, changed: 0, unchanged: 0, excluded: 1,
        unresolved: { "DCMFINSERV-EQ": "NSE listing is ineligible or missing." },
      },
    } : data);
  }));
  render(<MemoryRouter><ControlPanelPage /></MemoryRouter>);
  const button = await screen.findByRole("button", { name: "Verify and use earlier snapshot" });
  expect(requests).toEqual([]);
  fireEvent.click(button);
  await waitFor(() => expect(screen.getByText(/1 added.*1 excluded/)).toBeInTheDocument());
  fireEvent.click(screen.getByText("1 record needs review"));
  expect(screen.getByText(/DCMFINSERV-EQ/)).toBeInTheDocument();
  expect(requests).toHaveLength(1);
});
