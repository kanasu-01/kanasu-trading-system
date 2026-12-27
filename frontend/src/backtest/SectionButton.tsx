import { usePopover } from "@/app/usePopover";
import { sections, type Section } from "./sections";

export function SectionButton({
  current,
  choose,
}: {
  current?: Section;
  choose: (id: Section) => void;
}) {
  const { open, show, box } = usePopover();
  const name = sections.find((s) => s.id === current)?.name ?? "Sections";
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
        <nav id="backtest-sections" className="section-grid" aria-label="Backtest sections">
          {sections.map((section) => (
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
