import type { Indicators as I } from "@/lib/types";

// Shown at the top of every view: what in this run is not real, in plain words.
export function Indicators({ ind }: { ind: I }) {
  const chips: string[] = [];
  if (ind.fixture) chips.push("Practice data");
  if (ind.replay) chips.push("Replayed");
  if (ind.synthetic_judgments) chips.push(ind.judge_backends.length > 1 ? "Partly made-up grades" : "Made-up grades");
  if (ind.billing.length === 1 && ind.billing[0] === "fake") chips.push("No real calls");
  chips.push(ind.mode === "offline" ? "Offline" : `Mode: ${ind.mode}`);
  return (
    <section className="indicators" aria-label="What in this run is not real" data-testid="indicators">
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
