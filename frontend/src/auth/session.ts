import { createContext } from "react";
import { apiRequest } from "@/api/apiClient";

export type Owner = {
  authenticated: true;
  username: string;
  status: string;
  account_type: string;
  changed: number;
  last_login: number;
  now: number;
  idle: number;
  absolute: number;
};
export type Session = Owner | { authenticated: false };
export function authRequest(action: string, data?: object) {
  return apiRequest<Session>(
    "/auth/" + action,
    {
      method: action === "session" ? "GET" : "POST",
      headers: { "Content-Type": "application/json" },
      body: data && JSON.stringify(data),
      signal: AbortSignal.timeout(15000),
    },
    "Unable to confirm authentication. Check the connection and retry.",
  );
}

export type FormName = "backtest" | "backtest-setup" | "walk-forward-setup" | "paper" | "wfa" | `strategy/${string}`;
export type Values = Record<string, string>;
export type Inputs = {
  values: Values;
  version: number;
  dirty?: boolean;
  base?: number;
  current?: number;
  revision?: number;
  saved?: number | null;
  request?: ReturnType<typeof crypto.randomUUID>;
};
export type Forms = Partial<Record<FormName, Inputs>>;

export const SessionContext = createContext<{
  owner: Owner | null;
  login: () => void;
  logout: () => void;
  passwordChanged: () => void;
  warning: boolean;
  forms: Forms;
  edit: (key: FormName, values: Values) => void;
  save: () => void;
  saving: boolean;
  reload: (key: FormName) => void;
} | null>(null);
