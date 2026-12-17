import { useState, type ReactNode } from "react";
import { useMarket } from "./useMarket";
import { marketTime } from "@/lib/display";
import "./market.css";
export function Facts({ value }: { value: unknown }): ReactNode {
  if (value == null || value === "") return "Unknown";
  if (Array.isArray(value))
    return value.length
      ? value.map((part, i) => (
          <div className="fact" key={i}>
            <Facts value={part} />
          </div>
        ))
      : "None recorded";
  if (typeof value === "object")
    return (
      <dl>
        {Object.entries(value).map(([key, v]) => (
          <div key={key}>
            <dt>{key.replaceAll("_", " ")}</dt>
            <dd>
              {v == null &&
              [
                "strike",
                "side",
                "expiry",
                "underlying",
                "cutoff",
                "settlement",
              ].includes(key) &&
              "kind" in value &&
              (["strike", "side"].includes(key)
                ? value.kind !== "Option"
                : !["Future", "Option"].includes(String(value.kind))) ? (
                "Not applicable"
              ) : (
                <Facts value={v} />
              )}
            </dd>
          </div>
        ))}
      </dl>
    );
  if (
    typeof value === "string" &&
    /^\d{4}-\d\d-\d\dT\d\d:/.test(value) &&
    Number.isFinite(Date.parse(value))
  )
    return marketTime(value);
  return String(value);
}
export function Evidence({ id }: { id: string }) {
  const [open, toggle] = useState(false);
  const { data, status } = useMarket<{ market: object | null }>(
    open ? "/market/evidence?result=" + encodeURIComponent(id) : "",
  );
  return (
    <details className="market" onToggle={(e) => toggle(e.currentTarget.open)}>
      <summary>Recorded instruments and sessions</summary>
      {status ??
        (data?.market ? (
          <Facts value={data.market} />
        ) : (
          <p>
            Original market records unavailable. Use the recorded result for
            review and verify the listing before a new evaluation.
          </p>
        ))}
    </details>
  );
}
