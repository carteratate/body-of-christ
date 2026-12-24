import { COMPONENT_KEYS, type ComponentKey } from "./format";
import { PRESETS } from "./plain";
import type { WeightRow } from "./types";

// The arithmetic of the weighting controls. The browser re-adds the saved parts at once; the
// ranges take thousands of redraws, so the read API works those out.

export type Weights = Record<ComponentKey, number>;

export const totalOf = (w: Weights) => COMPONENT_KEYS.reduce((s, k) => s + w[k], 0);

/** The same proportions, adding up to `to`, rounded so that they still do. */
export function scaled(w: Weights, to = 1, digits = 12): Weights {
  const total = totalOf(w);
  if (total <= 0) return w;
  const step = 10 ** -digits;
  const out = Object.fromEntries(
    COMPONENT_KEYS.map((k) => [k, Number(((w[k] * to) / total).toFixed(digits))]),
  ) as Weights;
  // Rounding can miss the total by a step or two: the largest weight takes the difference.
  const big = COMPONENT_KEYS.reduce((a, b) => (out[b] > out[a] ? b : a));
  const off = to - totalOf(out);
  if (Math.abs(off) >= step / 2) out[big] = Number((out[big] + off).toFixed(digits));
  return out;
}

/** The named weighting these are, if any, whatever they add up to. */
export function presetOf(w: Weights): string | null {
  if (totalOf(w) <= 0) return null;
  const s = scaled(w);
  return (
    Object.entries(PRESETS).find(([, p]) => COMPONENT_KEYS.every((k) => Math.abs(p.weights[k] - s[k]) < 1e-6))?.[0] ?? null
  );
}

export const scoreOf = (parts: Weights, w: Weights) => COMPONENT_KEYS.reduce((s, k) => s + w[k] * parts[k], 0);

/** Only questions every setup is graded on, so no two averages rest on different ones. */
export const comparable = (rows: WeightRow[], arms: string[]) => rows.filter((r) => arms.every((a) => r.parts[a]));

export type Standing = { arm: string; score: number; place: number; points: Weights };

export function standings(rows: WeightRow[], arms: string[], w: Weights): Standing[] {
  const n = rows.length;
  if (!n) return [];
  return arms
    .map((arm) => {
      const points = Object.fromEntries(
        COMPONENT_KEYS.map((k) => [k, (w[k] * rows.reduce((s, r) => s + r.parts[arm][k], 0)) / n]),
      ) as Weights;
      return { arm, points, score: totalOf(points), place: 0 };
    })
    .sort((a, b) => b.score - a.score)
    .map((s, i) => ({ ...s, place: i + 1 }));
}

/** From one setup to another on each question, under these weights and the official ones. */
export function changes(rows: WeightRow[], from: string, to: string, w: Weights) {
  return rows
    .map((r) => {
      const [a, b] = [scoreOf(r.parts[from], w), scoreOf(r.parts[to], w)];
      const official = scoreOf(r.parts[to], PRESETS.original.weights) - scoreOf(r.parts[from], PRESETS.original.weights);
      return { case_id: r.case_id, question: r.question, from: a, to: b, by: b - a, official };
    })
    .sort((x, y) => Math.abs(y.by) - Math.abs(x.by));
}
