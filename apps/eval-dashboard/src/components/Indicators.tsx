import type { Indicators as I } from "@/lib/types";

// Shown at the top of every view: what in this run is not real.
export function Indicators({ ind }: { ind: I }) {
  const chips: string[] = [];
  if (ind.fixture) chips.push("Fixture");
  if (ind.replay) chips.push("Replay");
  if (ind.synthetic_judgments) chips.push("Synthetic judgments");
  if (ind.billing.length === 1 && ind.billing[0] === "fake") chips.push("Fake providers");
  chips.push(`Mode: ${ind.mode}`);
  return (
    <section className="indicators" aria-label="What this run is" data-testid="indicators">
      <div className="chips">
        {chips.map((c) => (
          <span className="chip" key={c}>
            {c}
          </span>
        ))}
      </div>
      {ind.notes.length > 0 && (
        <ul>
          {ind.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
