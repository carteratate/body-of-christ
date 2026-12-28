import type { SelectionCandidate, SelectionFate, SelectionPlace, SelectionReport, WeightView } from "./types";

// The final-selection view's own logic, kept apart from what it draws.

export const GRADE_ROWS = [
  ["4", "Exceptional"],
  ["3", "Strong"],
  ["2", "Supporting"],
  ["1", "Weak"],
  ["0", "Irrelevant"],
  ["ungraded", "Not graded yet"],
] as const;
export type GradeRow = (typeof GRADE_ROWS)[number][0] | "all";
export type StageColumn = "available" | "passed" | "shown";

export type Change = "same" | "up" | "down" | "added" | "removed";
export const CHANGE: Record<Change, string> = {
  same: "same place",
  up: "moved up",
  down: "moved down",
  added: "new here",
  removed: "dropped",
};

export function isShown(p: SelectionPlace): p is { shown: number } {
  return "shown" in p;
}

/** Going from one list to another, what became of each passage in either. */
export function compareLists(from: string[], to: string[]): Map<string, Change> {
  const out = new Map<string, Change>();
  const at = new Map(from.map((id, i) => [id, i]));
  to.forEach((id, i) => {
    const was = at.get(id);
    out.set(id, was === undefined ? "added" : was === i ? "same" : was > i ? "up" : "down");
  });
  for (const id of from) if (!out.has(id)) out.set(id, "removed");
  return out;
}

export function rankOf(c: SelectionCandidate, ranking: string) {
  return ranking === "cohere" ? c.cohere : c.rankings[ranking];
}

/** The candidates one cell of the grade-by-step table counts. */
export function inCell(
  all: SelectionCandidate[],
  arm: { arm_id: string; ranking: string },
  row: GradeRow,
  column: StageColumn,
): SelectionCandidate[] {
  const picked = all.filter(
    (c) =>
      (row === "all" || String(c.grade ?? "ungraded") === row) &&
      (column === "available" ||
        (column === "passed" ? !!rankOf(c, arm.ranking)?.fit : isShown(c.setups[arm.arm_id]))),
  );
  const place = (c: SelectionCandidate) => {
    const p = c.setups[arm.arm_id];
    return column === "shown" && isShown(p) ? p.shown : (rankOf(c, arm.ranking)?.rank ?? Infinity);
  };
  return picked.sort((a, b) => place(a) - place(b));
}

/** The weakest of the cards a missed passage outgrades: lowest grade, and the last of those. */
export function weakest(ids: string[], shown: string[], grade: (id: string) => number | null): string | null {
  let best: string | null = null;
  for (const id of shown) {
    if (!ids.includes(id)) continue;
    if (best === null || (grade(id) ?? 9) <= (grade(best) ?? 9)) best = id;
  }
  return best;
}

export type Verdict = "clear" | "likely" | "unclear" | "few" | "none";
export const FEW = 10;

/** How far a difference can be trusted, from its two ranges. The strict one allows for the
 * number of comparisons made at once. */
export function verdict(n: number, range: number[] | null, strict: number[] | null): Verdict {
  if (n === 0) return "none";
  if (n < FEW) return "few";
  const off = (r: number[] | null) => r !== null && (r[0] > 0 || r[1] < 0);
  if (off(strict)) return "clear";
  return off(range) ? "likely" : "unclear";
}
export const VERDICT_TEXT: Record<Verdict, string> = {
  clear: "a clear difference",
  likely: "a likely difference",
  unclear: "can't tell: could be chance",
  few: `too few questions to say (under ${FEW})`,
  none: "nothing graded yet",
};

/** How often the score agreed with the list the judge preferred, over every pair of setups. */
export function agreementTotals(view: WeightView): { same: number; opposite: number; level: number } {
  return Object.values(view.agreement).reduce(
    (t, a) => ({ same: t.same + a.same, opposite: t.opposite + a.opposite, level: t.level + a.score_level }),
    { same: 0, opposite: 0, level: 0 },
  );
}

export function signed(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined) return "—";
  const t = Math.abs(v).toFixed(digits);
  return Number(t) === 0 ? t : `${v > 0 ? "+" : "−"}${t}`;
}

export function range(r: number[] | null): string {
  return r === null ? "—" : `${signed(r[0])} to ${signed(r[1])}`;
}

/** The questions worth opening first: the biggest swings between two setups. */
export function swings(report: SelectionReport, a: string, b: string, keep = 5) {
  // The overall score needs the whole list graded. Without it on either side, both sides use
  // the points from the passages alone, which run to 75 and not 100.
  return report.questions
    .flatMap((q) => {
      const whole = typeof q.scores[a]?.Q === "number" && typeof q.scores[b]?.Q === "number";
      const x = q.scores[a]?.[whole ? "Q" : "base"];
      const y = q.scores[b]?.[whole ? "Q" : "base"];
      return q.profile === "open" && typeof x === "number" && typeof y === "number" && x !== y
        ? [{ case_id: q.case_id, question: q.question, by: y - x, whole }]
        : [];
    })
    .sort((p, q) => Math.abs(q.by) - Math.abs(p.by))
    .slice(0, keep);
}

export function fateText(f: SelectionFate, fates: Record<string, string>): string {
  return fates[f.fate] ?? fates.other ?? f.fate;
}
