import { marketTime } from "@/lib/display";

type Point = { at: string; value: number };

/** One line over time. The exact values are in the table under the charts. */
export function Trend({
  name,
  points,
  format,
  tone,
}: {
  name: string;
  points: Point[];
  format: (value: number) => string;
  tone: "accent" | "loss";
}) {
  if (points.length < 2) return <p>{name}: not enough recorded points to draw.</p>;
  const values = points.map((p) => p.value);
  const low = values.reduce((a, b) => Math.min(a, b));
  const high = values.reduce((a, b) => Math.max(a, b));
  const span = high - low || 1;
  const line = values
    .map((v, i) => ((i / (values.length - 1)) * 1000).toFixed(1) + "," + (10 + ((high - v) / span) * 180).toFixed(1))
    .join(" ");
  return (
    <figure className="trend">
      <figcaption>
        {name} · highest {format(high)} · lowest {format(low)}
      </figcaption>
      <svg viewBox="0 0 1000 200" preserveAspectRatio="none" role="img" aria-label={name}>
        <polyline className={tone} points={line} vectorEffect="non-scaling-stroke" />
      </svg>
      <div>
        <span>{marketTime(points[0].at)}</span>
        <span>{marketTime(points[points.length - 1].at)}</span>
      </div>
    </figure>
  );
}
