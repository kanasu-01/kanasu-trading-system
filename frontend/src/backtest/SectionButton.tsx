import { usePopover } from "@/app/usePopover";

export function SectionButton<S extends string>({
  current,
  choose,
  items,
  label = "Backtest sections",
}: {
  current?: S;
  choose: (id: S) => void;
  items: readonly { id: S; name: string }[];
  label?: string;
}) {
  const { open, show, box } = usePopover();
  const name = items.find((s) => s.id === current)?.name ?? "Sections";
  return (
    <div className="section-menu" ref={box}>
      <button
        className="section-button"
        aria-expanded={open}
        aria-controls="backtest-sections"
        onClick={() => show(!open)}
      >
        {name} ▾
      </button>
      {open && (
        <nav id="backtest-sections" className="section-grid" aria-label={label}>
          {items.map((section) => (
            <button
              key={section.id}
              aria-pressed={section.id === current}
              onClick={() => {
                show(false);
                choose(section.id);
              }}
            >
              {section.name}
            </button>
          ))}
        </nav>
      )}
    </div>
  );
}
