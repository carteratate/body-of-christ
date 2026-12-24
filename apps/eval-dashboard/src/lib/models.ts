import type { ModelRow } from "./types";

// The model comparison's own logic, kept apart from what it draws. Nothing here names a model.

type Axis = { label: string; short: string; better: "up" | "down"; get: (m: ModelRow) => number | null; show: (v: number) => string };
const dollars = (v: number) => `$${v < 0.01 ? v.toFixed(4) : v.toFixed(3)}`;
const seconds = (v: number) => `${v.toFixed(1)} s`;
const points = (v: number) => v.toFixed(1);

export const AXES = {
  seconds: { label: "typical time of this step", short: "typical time", better: "down", get: (m) => m.speed.median, show: seconds },
  slow: { label: "slow-case time of this step (95 of 100 are faster)", short: "slow-case time", better: "down", get: (m) => m.speed.p95, show: seconds },
  step_cost: { label: "cost of this step, per search", short: "cost of this step", better: "down", get: (m) => m.cost.per_answer_usd, show: dollars },
  search_cost: { label: "estimated cost of the whole search", short: "whole search", better: "down", get: (m) => m.cost.search_usd, show: dollars },
  first_try: {
    label: "share of questions answered at the first try", short: "first try", better: "up",
    get: (m) => (m.reliability.questions ? (100 * m.reliability.first_try) / m.reliability.questions : null), show: (v) => `${v.toFixed(0)}%`,
  },
  original: { label: "overall score (official weights)", short: "overall score", better: "up", get: (m) => m.profiles.original ?? m.scores.Q, show: points },
  balanced: { label: "overall score (balanced weights)", short: "balanced score", better: "up", get: (m) => m.profiles.balanced, show: points },
  reader: { label: "overall score (reader-focused weights)", short: "reader-focused score", better: "up", get: (m) => m.profiles.reader, show: points },
  base: { label: "points from the passages alone (out of 75)", short: "passage points", better: "up", get: (m) => m.scores.base, show: points },
} satisfies Record<string, Axis>;
export type AxisKey = keyof typeof AXES;

export type Point = { m: ModelRow; x: number; y: number; frontier: boolean };

/** The models that have both numbers. One is on the frontier when no other is at least as good
 * on both and better on one. */
export function plotted(models: ModelRow[], x: AxisKey, y: AxisKey): Point[] {
  const [ax, ay]: Axis[] = [AXES[x], AXES[y]];
  const up = (a: Axis, v: number) => (a.better === "up" ? v : -v);
  const pts = models.flatMap((m) => {
    const [px, py] = [ax.get(m), ay.get(m)];
    return px === null || py === null ? [] : [{ m, x: px, y: py }];
  });
  return pts.map((p) => ({
    ...p,
    frontier: !pts.some(
      (o) =>
        up(ax, o.x) >= up(ax, p.x) && up(ay, o.y) >= up(ay, p.y) && (up(ax, o.x) > up(ax, p.x) || up(ay, o.y) > up(ay, p.y)),
    ),
  }));
}

/** Best score first; a model with none goes last, in the order it was listed. */
export function ranked(models: ModelRow[], by: "original" | "balanced" | "reader" = "original"): ModelRow[] {
  return [...models].sort((a, b) => (AXES[by].get(b) ?? -1) - (AXES[by].get(a) ?? -1));
}

export const usdSmall = dollars;

/** "Beaten by" in words: another model at least as good, as quick and as cheap, and better in one. */
export function tradeoff(m: ModelRow, title: (key: string) => string): string {
  if (m.kind === "saved") return "not compared: its answers are from an earlier experiment";
  if (m.beaten_by === null) return "not enough numbers yet";
  return m.beaten_by.length ? `no: ${m.beaten_by.map(title).join(" and ")} did at least as well on all three` : "yes";
}

export const PROBLEM: Record<string, string> = {
  malformed_json: "the answer was not readable",
  wrong_shape: "the answer had another shape than asked",
  missing_scores: "some candidates got no score",
  duplicate_positions: "a candidate was scored twice",
  unknown_positions: "it scored candidates that do not exist",
  wrong_order: "the scores came in another order than asked",
  score_out_of_range: "a score was not between 0 and 1",
  refused_by_production: "production's own checks refuse the answer",
  truncated: "the answer was cut off at its length limit",
  refused: "the model refused",
  context_window: "the question was too long for the model",
  incomplete: "the answer stopped early",
  rate_limited: "the provider asked us to slow down",
  overloaded: "the provider was overloaded",
  timeout: "no answer in time",
  connection: "the connection broke",
  provider_error: "the provider had an error",
  bad_request: "the provider refused the request's settings",
  no_access: "this account has no access to the model",
};
