import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { apiRequest } from "@/api/apiClient";
import { intervals } from "@/chart/model";
import { CatalogueChoice } from "@/components/CatalogueChoice";
import type { Catalogue } from "@/components/MarketSearch";
import { defaults } from "@/components/orderSettings";
import { Assumptions } from "@/components/Orders";
import { useMarket } from "@/components/useMarket";
import { Select } from "./Fields";
import { post, stocksLabel, type Entry, type Setup, type Stock } from "./model";

export function NamedSetups({ id }: { id: string }) {
  const [refresh, reload] = useState(0);
  const { data, status } = useMarket<Entry[]>("/strategies", refresh);
  const entry = data?.find((r) => r.id === id && r.record?.state === "Current");
  return (
    <>
      <Link to="/strategies">Back to Strategies</Link>
      <h1>Named setups</h1>
      {status}
      {entry?.record && (
        <SetupEditor key={entry.version} entry={entry} refresh={() => reload(refresh + 1)} />
      )}
      {data && !entry?.record && <p role="alert">Choose a current saved strategy.</p>}
    </>
  );
}

function SetupEditor({ entry, refresh }: { entry: Entry; refresh: () => void }) {
  const record = entry.record!;
  const revisions = record.revisions.map((_, i) => String(i + 1)).reverse();
  const [selected, select] = useState("");
  const [revision, chooseRevision] = useState(revisions[0]);
  const [form, edit] = useState<Partial<Setup>>({ settings: defaults });
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const [choosing, chooseMode] = useState("");
  const [missing, report] = useState<string[]>([]);
  const { data, status } = useMarket<Catalogue>("/market?historical=true");
  const definition = record.revisions[Number(revision) - 1].definition;
  const fields = definition.rules;
  const mode = definition.execution_mode;
  const listings = data?.items ?? [];
  const listing = (key?: string | null) => [...listings].reverse().find((row) => row.id === key);
  const picked = mode === "Same instrument" ? form.stocks ?? [] : [];
  const several = choosing || (form.stock_list ? "NIFTY 50" : picked.length ? "Several stocks" : "One stock");
  const many = mode === "Same instrument" && several !== "One stock";
  const exchange = mode ? (many ? "NSE" : form.exchange) : listing(fields.signal)?.exchange;
  const signal = mode ? (many ? picked[0]?.instrument : form.signal) : fields.signal;
  const interval = mode ? form.interval : fields.interval;
  const execution = mode === "Same instrument" ? undefined : mode ? form.execution : fields.execution;
  const underlying = mode ? form.underlying : fields.rule?.underlying;
  const choices = listings.filter((row) => row.exchange === exchange);
  const settings = form.settings ?? defaults;
  const label = (key?: string | null) => listing(key)?.symbol ?? key ?? "Choose a listing";

  function update(values: Partial<Setup>) {
    edit({ ...form, ...values });
  }

  function chooseStocks(stocks: Stock[], name: Setup["stock_list"] = null, date: string | null = null) {
    update({ stocks, stock_list: name, list_date: date, exchange: "NSE" });
  }

  async function fromNse<T>(path: string, body?: object) {
    wait(true);
    fail("");
    try {
      return await apiRequest<T>(path, {
        ...(body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
        signal: AbortSignal.timeout(60_000),
      }, "NSE's list could not be read.");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }

  async function nifty() {
    const found = await fromNse<{ date: string; stocks: Stock[]; missing: string[] }>("/backtesting/stocks/nifty50");
    if (!found) return;
    report(found.missing);
    chooseStocks(found.stocks, "NIFTY 50", found.date);
  }

  async function add(instrument: string | undefined) {
    if (!instrument || picked.some((s) => s.instrument === instrument)) return;
    const found = await fromNse<Stock[]>("/backtesting/stocks/listed", { instruments: [instrument] });
    if (found) chooseStocks([...picked, ...found]);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!exchange || !signal || !interval || busy) return;
    wait(true);
    fail("");
    const values = {
      name: form.name, revision: Number(revision), exchange, signal, execution,
      underlying, interval, capital: form.capital, settings, overrides: form.overrides ?? {},
      ...(many && { stocks: picked, stock_list: form.stock_list, list_date: form.list_date }),
    };
    try {
      await apiRequest("/strategies/" + entry.id + "/setups/" + (selected || crypto.randomUUID()), {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ values, version: entry.version, request: crypto.randomUUID() }),
      }, "The setup could not be saved.");
      refresh();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }

  async function convert() {
    if (!window.confirm("Create a reusable revision and keep the original revision and its results?")) return;
    wait(true);
    fail("");
    try {
      await post(entry.id + "/manage", {
        version: entry.version, request: crypto.randomUUID(),
        values: { kind: "Make reusable", revision: Number(revision) },
      });
      refresh();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }

  return (
    <>
      <p>{record.name}. Save the instrument, timeframe and simulation defaults once.</p>
      {Object.entries(record.setups ?? {}).map(([id, versions]) => {
        const setup = versions.at(-1)!;
        return (
          <p key={id}>
            {setup.name} · v{versions.length} · {setup.exchange} ·{" "}
            {setup.stocks?.length ? stocksLabel(setup) : label(setup.signal)} · {setup.interval}{" "}
            <button onClick={() => {
              select(id);
              chooseMode("");
              report([]);
              chooseRevision(String(setup.revision));
              edit(setup);
              fail("");
            }}>Edit setup</button>
          </p>
        );
      })}
      {selected && <button onClick={() => {
        select("");
        chooseMode("");
        report([]);
        edit({ settings: defaults });
      }}>New setup</button>}
      {error && <p role="alert">{error}</p>}
      {status}
      <form onSubmit={save}>
        <fieldset disabled={busy}>
          <legend>{selected ? "Save a new setup version" : "New named setup"}</legend>
          <label>Setup name <input required maxLength={180} value={form.name ?? ""}
            onChange={(e) => update({ name: e.target.value })} /></label>
          <Select label="Strategy revision" value={revision} options={revisions}
            set={(value) => { chooseRevision(value); update({ overrides: {} }); }} />
          {!mode ? (
            <>
              <p>Fixed by revision {revision} · {exchange ?? "Exchange unavailable"} · {label(signal)} · {interval}</p>
              <button type="button" onClick={convert}>Create reusable revision</button>
            </>
          ) : (
            <>
              {mode === "Same instrument" && (
                <Select label="Stocks" value={several} options={["One stock", "Several stocks", "NIFTY 50"]}
                  set={(value) => {
                    chooseMode(value);
                    report([]);
                    update({ stocks: [], stock_list: null, list_date: null });
                  }} />
              )}
              {!many && (
                <>
                  <Select label="Exchange" value={exchange} options={["NSE", "BSE"]}
                    set={(value) => update({ exchange: value, signal: undefined, execution: undefined, underlying: undefined })} />
                  <CatalogueChoice label="Signal instrument" value={signal} selected={listing(signal)}
                    items={choices} choose={(value) => update({ signal: value })} />
                </>
              )}
              {many && several === "NIFTY 50" && (
                <>
                  <button type="button" onClick={nifty}>
                    {picked.length ? "Read today's NIFTY 50 list again" : "Get today's NIFTY 50 list from NSE"}
                  </button>
                  {!!picked.length && (
                    <p>{picked.length} stocks · list of {form.list_date}: {picked.map((s) => s.symbol).join(", ")}</p>
                  )}
                  {!!missing.length && <p role="alert">Not in your instrument list: {missing.join(", ")}</p>}
                </>
              )}
              {many && several === "Several stocks" && (
                <>
                  <CatalogueChoice label="Add a stock" items={choices.filter((item) => item.kind === "Equity")} choose={add} />
                  <p>{picked.length ? `${picked.length} stocks chosen` : "No stock chosen yet."}</p>
                  {picked.map((stock) => (
                    <button key={stock.instrument} type="button" aria-label={"Remove " + stock.symbol}
                      onClick={() => chooseStocks(picked.filter((s) => s.instrument !== stock.instrument))}>
                      {stock.symbol} ✕
                    </button>
                  ))}
                </>
              )}
              {mode === "Separate instrument" && (
                <CatalogueChoice label="Execution instrument" value={execution ?? undefined} selected={listing(execution)}
                  items={choices.filter((item) => item.kind !== "Index")} choose={(value) => update({ execution: value })} />
              )}
              {mode === "Contract rule" && (
                <CatalogueChoice label="Underlying reference" value={underlying ?? undefined} selected={listing(underlying)}
                  items={choices.filter((item) => ["Equity", "Index"].includes(item.kind))}
                  choose={(value) => update({ underlying: value })} />
              )}
              <Select label="Signal timeframe" value={interval} options={intervals}
                set={(value) => update({ interval: value, settings: { ...settings, resolution: value } })} />
            </>
          )}
          {definition.parameters.filter((p) => p.configurable).map((p) => (
            <label key={p.name}>{p.name} <input value={form.overrides?.[p.name] ?? p.default}
              onChange={(e) => update({ overrides: { ...form.overrides, [p.name]: e.target.value } })} /></label>
          ))}
          <label>Starting capital (INR) <input required type="number" min="0.01" step="any"
            value={form.capital ?? ""} onChange={(e) => update({
              capital: e.target.value ? e.target.valueAsNumber : undefined,
            })} /></label>
          {interval && <Assumptions fees={false} value={settings} interval={interval} set={(value) => update({ settings: value })} />}
          <button type="submit" disabled={!signal || !exchange || !interval}>Save setup</button>
        </fieldset>
      </form>
    </>
  );
}
