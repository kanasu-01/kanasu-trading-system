// @vitest-environment-options {"url":"https://localhost/"}
import {
  act,
  fireEvent,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, it, expect, vi } from "vitest";
import App from "@/App";
import { apiRequest } from "@/api/apiClient";

const response = (payload: object, status = 200) =>
  new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
const owner = {
  authenticated: true,
  username: "fixture",
  status: "Active",
  account_type: "Owner",
  now: 1000,
  idle: 605800,
  absolute: 2593000,
  changed: 998,
  last_login: 1000,
};
const client = vi.fn();

function open(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}
beforeEach(() => {
  localStorage.clear();
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  client.mockReset();
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    // Track navigation preferences independently of login and business requests.
    if (url === "/api/workspace/location") {
      if (init?.method === "PUT") {
        expect(JSON.parse(init.body as string).values).toEqual({
          page: "/portfolio",
        });
      }
      return Promise.resolve(
        response({ version: 0, base: 0, values: {}, saved: null }),
      );
    }
    return client(url, init);
  });
});
afterEach(() => vi.unstubAllGlobals());

describe("Owner access", () => {
  it.each([
    "/settings",
    "/control-panel",
    "/account",
    "/wfa?attempt=private",
    "/backtest?evidence=private",
    "/backtest",
    "/portfolio",
    "/paper",
    "/replay?evidence=saved",
  ])("does not fetch or display private content at %s", async (path) => {
    client.mockImplementation(() => response({ authenticated: false }));
    open(path);
    const dialog = await screen.findByRole("dialog");
    expect(screen.getByText("Welcome to Kanasu")).toBeInTheDocument();
    expect(
      client.mock.calls.every(([url]) => url === "/api/auth/session"),
    ).toBe(true);
    fireEvent.click(within(dialog).getByText("Cancel"));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
  it("explains an invalid address without loading private records", async () => {
    client.mockImplementation(() => response({ authenticated: false }));
    open("/invalid?evidence=private");
    expect(await screen.findByText("Page unavailable")).toBeVisible();
    expect(screen.queryByText(/private/)).toBeNull();
    expect(
      screen.getByRole("link", { name: "return to the Dashboard" }),
    ).toHaveAttribute("href", "/");
    expect(
      client.mock.calls.every(([url]) => url === "/api/auth/session"),
    ).toBe(true);
  });
  it("retains a valid route and prevents duplicate or automatic operations", async () => {
    let finish!: (response: Response) => void;
    client
      .mockImplementationOnce(() => response({ authenticated: false }))
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finish = resolve;
          }),
      );
    open("/portfolio?next=https://example.invalid");
    const dialog = within(await screen.findByRole("dialog"));
    const input = dialog.getByLabelText("Password");
    expect(input).toHaveAttribute("autocomplete", "current-password");
    expect(input).toHaveAttribute("type", "password");
    const secret = crypto.randomUUID();
    fireEvent.change(input, { target: { value: secret } });
    fireEvent.change(dialog.getByLabelText("Username"), {
      target: { value: "fixture" },
    });
    const form = input.closest("form")!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(client).toHaveBeenCalledTimes(2);
    const [url, options] = client.mock.calls[1];
    expect(url).toBe("/api/auth/login");
    expect(options).toMatchObject({
      method: "POST",
      credentials: "same-origin",
      cache: "no-store",
      redirect: "error",
      headers: { "X-Kanasu": "1" },
    });
    expect(
      JSON.stringify(localStorage) + JSON.stringify(sessionStorage),
    ).not.toContain(secret);
    await act(async () => finish(response(owner)));
    expect(await screen.findByText("Portfolio Dashboard")).toBeInTheDocument();
    expect(client).toHaveBeenCalledTimes(2);
  });
  it("distinguishes invalid credentials from interrupted login", async () => {
    client
      .mockImplementationOnce(() => response({ authenticated: false }))
      .mockImplementationOnce(() =>
        response(
          {
            code: "invalid_credentials",
            message: "Incorrect username or password.",
          },
          401,
        ),
      )
      .mockRejectedValueOnce(new Error());
    open("/account");
    const dialog = within(await screen.findByRole("dialog"));
    const input = dialog.getByLabelText("Password");
    const form = input.closest("form")!;
    fireEvent.submit(form);
    expect(await dialog.findByRole("alert")).toHaveTextContent(
      "Incorrect username or password.",
    );
    fireEvent.submit(form);
    await waitFor(() =>
      expect(dialog.getByRole("alert")).toHaveTextContent(
        "Check the connection",
      ),
    );
    expect(screen.queryByText("Account overview")).not.toBeInTheDocument();
  });
  it("prompts on rejected operations without replay after authentication", async () => {
    client
      .mockImplementationOnce(() => response(owner))
      .mockImplementationOnce(() =>
        response({ code: "expired", message: "Log in again." }, 401),
      )
      .mockImplementationOnce(() => response(owner));
    open("/portfolio");
    expect(await screen.findByText("Portfolio Dashboard")).toBeInTheDocument();
    await act(async () => {
      await expect(
        apiRequest("/backtest/run", { method: "POST" }, "failed"),
      ).rejects.toMatchObject({ status: 401 });
    });
    expect(screen.queryByText("Portfolio Dashboard")).not.toBeInTheDocument();
    const form = screen.getByLabelText("Password").closest("form")!;
    fireEvent.submit(form);
    expect(await screen.findByText("Portfolio Dashboard")).toBeInTheDocument();
    expect(
      client.mock.calls.filter(([url]) => url.endsWith("/run")),
    ).toHaveLength(1);
  });
});
