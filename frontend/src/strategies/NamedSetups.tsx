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
import { post, type Entry, type Setup } from "./model";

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
  const { data, status } = useMarket<Catalogue>("/market?historical=true");
  const definition = record.revisions[Number(revision) - 1].definition;
  const fields = definition.rules;
  const mode = definition.execution_mode;
  const listings = data?.items ?? [];
  const listing = (key?: string | null) => [...listings].reverse().find((row) => row.id === key);
  const exchange = mode ? form.exchange : listing(fields.signal)?.exchange;
  const signal = mode ? form.signal : fields.signal;
  const interval = mode ? form.interval : fields.interval;
  const execution = mode === "Same instrument" ? undefined : mode ? form.execution : fields.execution;
  const underlying = mode ? form.underlying : fields.rule?.underlying;
  const choices = listings.filter((row) => row.exchange === exchange);
  const settings = form.settings ?? defaults;
  const label = (key?: string | null) => listing(key)?.symbol ?? key ?? "Choose a listing";

  function update(values: Partial<Setup>) {
    edit({ ...form, ...values });
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!exchange || !signal || !interval || busy) return;
    wait(true);
    fail("");
    const values = {
      name: form.name, revision: Number(revision), exchange, signal, execution,
      underlying, interval, capital: form.capital, settings, overrides: form.overrides ?? {},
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
            {setup.name} · v{versions.length} · {setup.exchange} · {label(setup.signal)} · {setup.interval}{" "}
            <button onClick={() => {
              select(id);
              chooseRevision(String(setup.revision));
              edit(setup);
              fail("");
            }}>Edit setup</button>
          </p>
        );
      })}
      {selected && <button onClick={() => {
        select("");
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
              <Select label="Exchange" value={exchange} options={["NSE", "BSE"]}
                set={(value) => update({ exchange: value, signal: undefined, execution: undefined, underlying: undefined })} />
              <CatalogueChoice label="Signal instrument" value={signal} selected={listing(signal)}
                items={choices} choose={(value) => update({ signal: value })} />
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
