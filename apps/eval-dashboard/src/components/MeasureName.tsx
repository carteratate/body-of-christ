import type { SelectionMeasure } from "@/lib/types";

// A final-selection measure's name, with its meaning and formula one tap away.
export function MeasureName({ m }: { m: SelectionMeasure }) {
  return (
    <>
      {m.label}
      {"\u2060"}
      <details className="def">
        <summary aria-label={`What ${m.label} means`}>ⓘ</summary>
        <div role="note">
          <p>{m.plain}</p>
          <p className="muted">How it is worked out: {m.formula}.</p>
          {m.better === "down" && <p className="muted">Lower is better.</p>}
        </div>
      </details>
    </>
  );
}
