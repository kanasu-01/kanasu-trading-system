import { useState } from "react";
import {
  catalogue,
  title,
  type Study,
  type Style,
  type Preferences,
} from "./model";

const colors = ["#3486dc", "#dc8a21", "#ae5ae3", "#0c9995", "#ce487e"];
function Settings({
  item,
  index,
  change,
  remove,
}: {
  item: Study;
  index: number;
  change: (s: Study) => void;
  remove: () => void;
}) {
  const [params, edit] = useState(item.params.map(String));
  const invalid = params.some(
    (s, i) =>
      !Number.isFinite(+s) ||
      +s <= 0 ||
      +s > 1000 ||
      (!Number.isInteger(+s) &&
        !(i === 1 && ["Bollinger", "Supertrend"].includes(item.name))),
  );
  const order = item.name === "MACD" && +params[0] >= +params[1];
  return (
    <article>
      <div className="tools">
        <label>
          <input
            type="checkbox"
            checked={item.visible}
            onChange={(e) => change({ ...item, visible: e.target.checked })}
          />{" "}
          {index + 1}. {title(item)}
        </label>
        <button onClick={remove}>Remove {title(item)}</button>
      </div>
      <div className="fields">
        {catalogue[item.name][2].map((name, i) => (
          <label key={name}>
            {name}
            <input
              type="number"
              min="0"
              max="1000"
              step="any"
              value={params[i]}
              onChange={(e) =>
                edit(params.map((v, j) => (i === j ? e.target.value : v)))
              }
            />
          </label>
        ))}
        {["EMA", "SMA", "RSI", "MACD", "Bollinger"].includes(item.name) && (
          <label>
            Price input
            <select
              value={item.source}
              onChange={(e) => change({ ...item, source: e.target.value })}
            >
              {["open", "high", "low", "close"].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        )}
        <label>
          Colour
          <input
            type="color"
            defaultValue={item.color}
            onBlur={(e) => {
              if (e.target.value !== item.color)
                change({ ...item, color: e.target.value });
            }}
          />
        </label>
        {params.length > 0 && (
          <button
            disabled={invalid || order}
            onClick={() => change({ ...item, params: params.map(Number) })}
          >
            Apply settings
          </button>
        )}
      </div>
      {invalid || order ? (
        <p role="alert">
          {order
            ? "Fast must be shorter than slow."
            : "Use whole periods from 1 to 1,000. Multipliers may be positive decimals."}{" "}
          Previous settings retained.
        </p>
      ) : (
        params.join() !== item.params.join() && (
          <p>
            Apply settings to use these values.{" "}
            <button onClick={() => edit(item.params.map(String))}>
              Discard edits
            </button>
          </p>
        )
      )}
    </article>
  );
}

export function Controls({
  mode,
  style,
  adjust,
  prefs,
  save,
  recorded,
  initial,
}: {
  mode: string;
  style: Style;
  adjust: (s: Partial<Style>) => void;
  prefs: Preferences;
  save: (s: Preferences) => void;
  recorded: boolean;
  initial: Style;
}) {
  const [search, find] = useState("");
  const [name, rename] = useState("");
  const [note, tell] = useState("");
  const options = Object.keys(catalogue).filter((n) =>
    (n + " " + catalogue[n][0])
      .toLowerCase()
      .includes(search.trim().toLowerCase()),
  );
  const studies = style.studies;
  const list = (items: Study[]) => adjust({ studies: items, sizes: [] });
  const templates = prefs.templates;
  function store(old?: string) {
    const key = name.trim();
    if (!key || key.length > 180 || Object.hasOwn(templates, key)) {
      tell("Choose a distinct template name up to 180 characters.");
      return;
    }
    const next = { ...templates, [key]: old ? templates[old] : studies };
    if (old) delete next[old];
    save({ ...prefs, templates: next });
    rename("");
    tell("");
  }
  return (
    <>
      <div className="tools">
        {(
          [
            ["volume", "Volume"],
            ["oi", "Open interest"],
            ...(recorded
              ? [
                  ["fast", "Fast SMA"],
                  ["slow", "Slow SMA"],
                  ["signals", "Signals"],
                ]
              : []),
            ...(recorded
              ? [
                  ["markers", "Trade markers"],
                  ["zones", "Holding zones"],
                ]
              : mode === "Paper"
                ? [["markers", "Trade markers"]]
                : []),
          ] as [keyof Style, string][]
        ).map(([key, label]) => (
          <label key={key}>
            <input
              type="checkbox"
              checked={!!style[key]}
              onChange={(e) => adjust({ [key]: e.target.checked })}
            />{" "}
            {label}
          </label>
        ))}
      </div>
      <details>
        <summary>Indicators · {studies.length} added</summary>
        <label>
          Search indicators
          <input
            type="search"
            value={search}
            onChange={(e) => find(e.target.value)}
          />
        </label>
        <div className="tools">
          {options.map((n) => (
            <button
              key={n}
              title={catalogue[n][0]}
              disabled={studies.length >= 32}
              onClick={() =>
                list([
                  ...studies,
                  {
                    name: n,
                    params: catalogue[n][1],
                    source: "close",
                    visible: true,
                    color: colors[studies.length % colors.length],
                  },
                ])
              }
            >
              Add {n}
            </button>
          ))}
          {!options.length && "No matching indicators."}
        </div>
        {studies.map((s, i) => (
          <Settings
            key={i + title(s) + s.color}
            index={i}
            item={s}
            change={(v) => list(studies.map((x, j) => (i === j ? v : x)))}
            remove={() => list(studies.filter((_, j) => i !== j))}
          />
        ))}
      </details>
      <details>
        <summary>Indicator templates and chart defaults</summary>
        <label>
          Template name
          <input
            value={name}
            maxLength={180}
            onChange={(e) => rename(e.target.value)}
          />
        </label>
        <div className="tools">
          <button onClick={() => store()}>Save indicator template</button>
          <button onClick={() => save({ ...prefs, defaults: style })}>
            Use as default for new charts
          </button>
          <button
            onClick={() => {
              if (
                confirm(
                  "Reset this chart and new chart defaults? Named templates and results will be kept.",
                )
              )
                save({
                  ...prefs,
                  defaults: undefined,
                  views: { ...prefs.views, [mode]: initial },
                });
            }}
          >
            Reset preferences
          </button>
        </div>
        {note && <p role="alert">{note}</p>}
        {Object.entries(templates).map(([key, value]) => (
          <div className="tools" key={key}>
            <strong>{key}</strong>
            <button onClick={() => list(value)}>Apply template</button>
            <button
              onClick={() =>
                save({ ...prefs, templates: { ...templates, [key]: studies } })
              }
            >
              Update from chart
            </button>
            <button onClick={() => store(key)}>Rename to entered name</button>
            <button
              onClick={() => {
                if (confirm("Delete template “" + key + "”?")) {
                  const next = { ...templates };
                  delete next[key];
                  save({ ...prefs, templates: next });
                }
              }}
            >
              Delete template
            </button>
          </div>
        ))}
      </details>
    </>
  );
}
