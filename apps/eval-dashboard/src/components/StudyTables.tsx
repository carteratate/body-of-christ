import { num } from "@/lib/format";
import { PRESETS } from "@/lib/plain";
import { VERDICT_TEXT, range, signed, verdict } from "@/lib/selection";
import type { MadeOf, WeightView } from "@/lib/types";

// Tables the follow-up and the final study both show.

export const LABEL: Record<string, string> = {
  distinct: "says something new",
  corroboration: "independent support",
  elaboration: "adds detail",
  repetition: "repeats",
  none: "adds nothing useful",
};
const MADE: [string, string, number][] = [
  ["exceptional", "Exceptional cards", 1],
  ["strong", "Strong cards", 1],
  ["supporting", "Supporting cards", 1],
  ["weak", "Weak or irrelevant cards", 1],
  ["distinct", "Cards that say something new", 1],
  ["corroboration", "Cards that give independent support", 1],
  ["elaboration", "Cards that add detail", 1],
  ["repetition", "Cards that repeat", 1],
  ["none", "Cards that add nothing useful", 1],
  ["collections", "Collections", 1],
  ["works", "Works", 1],
  ["authors", "Named authors", 1],
  ["most_from_work", "Most cards from one work", 1],
  ["most_from_collection", "Most cards from one collection", 1],
  ["work_share", "Share of the list from its top work, %", 0],
  ["collection_share", "Share of the list from its top collection, %", 0],
];
/** What each setup's lists are made of, averaged over the questions. */
export function MakeUp({ averages, arms }: { averages: Record<string, MadeOf>; arms: Record<string, string> }) {
  const ids = Object.keys(arms);
  return (
    <div className="scroll">
      <table className="wrap-head" data-testid="composition">
        <thead>
          <tr>
            <th>Average per question</th>
            {ids.map((a) => (
              <th key={a} className="n">
                {arms[a]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {MADE.map(([k, name, digits]) => (
            <tr key={k}>
              <td>{name}</td>
              {ids.map((a) => (
                <td key={a} className="n">
                  {num(averages[a][k], digits)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The same grades under the three named weightings. */
export function Profiles({ profiles: v, arms }: { profiles: Record<string, WeightView>; arms: Record<string, string> }) {
  const keys = Object.keys(PRESETS);
  const setups = [...v.original.setups].sort((a, b) => a.place - b.place);
  return (
    <>
      <div className="scroll">
        <table className="wrap-head" data-testid="profiles">
          <thead>
            <tr>
              <th>Setup</th>
              {keys.map((k) => (
                <th key={k} className="n">
                  {PRESETS[k].label}: score (place)
                </th>
              ))}
              {keys.map((k) => (
                <th key={k} className="n">
                  {PRESETS[k].label}: against production
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {setups.map(({ arm_id }) => (
              <tr key={arm_id}>
                <td className="arm-meaning">{arms[arm_id]}</td>
                {keys.map((k) => {
                  const s = v[k].setups.find((x) => x.arm_id === arm_id)!;
                  return (
                    <td key={k} className="n">
                      {num(s.score)} ({s.place})
                    </td>
                  );
                })}
                {keys.map((k) => {
                  const d = v[k].setups.find((x) => x.arm_id === arm_id)!.against_production;
                  return (
                    <td key={k} className="n">
                      {d ? signed(d.mean) : "—"}
                      {d && (
                        <div className="small muted">
                          {range(d.strict_interval)}
                          <br />
                          {VERDICT_TEXT[verdict(d.n, d.interval, d.strict_interval)]}
                        </div>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">The ranges here are the strict ones, wide enough for all {v.original.planned} comparisons at once.</p>
      {keys.map((k) => {
        const moved = v[k].winner_changes;
        const a = Object.values(v[k].agreement).reduce((t, x) => [t[0] + x.same, t[1] + x.opposite, t[2] + x.score_level], [0, 0, 0]);
        return (
          <p key={k} className="small">
            <strong>{PRESETS[k].label}:</strong> scores the list the judge preferred side by side higher {a[0]} times, lower {a[1]}, level{" "}
            {a[2]}.{" "}
            {k !== "original" &&
              (moved.length
                ? `The top setup differs from the official one on ${moved.length} of ${v[k].questions} questions, ${moved.filter((m) => m.level).length} of them within half a point: ${moved.map((m) => m.question).join("; ")}.`
                : "The top setup is the official one on every question.")}
          </p>
        );
      })}
    </>
  );
}
