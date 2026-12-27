export function num(v: number | null | undefined, digits = 1): string {
  return v === null || v === undefined || Number.isNaN(v) ? "—" : v.toFixed(digits);
}

export function ms(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return v >= 1000 ? `${(v / 1000).toFixed(2)} s` : `${Math.round(v)} ms`;
}

// Amounts under a cent get a fifth decimal.
export function usd(v: number): string {
  const m = Math.abs(v);
  return `${v < 0 ? "−" : ""}$${m.toFixed(m !== 0 && m < 0.01 ? 5 : 4)}`;
}

export function percent(share: number | null | undefined): string {
  return share === null || share === undefined ? "—" : `${num(share * 100, 0)}%`;
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

export const COMPONENT_KEYS = ["R", "Y", "P", "C", "H"] as const;
export type ComponentKey = (typeof COMPONENT_KEYS)[number];

export const DEFAULT_WEIGHTS: Record<ComponentKey, number> = { R: 0.3, Y: 0.25, P: 0.2, C: 0.15, H: 0.1 };

export type ExploreParams = {
  weights: Record<ComponentKey, number>;
  signal: "original" | "position";
  yieldScale: number;
};

export const DEFAULT_EXPLORE: ExploreParams = { weights: DEFAULT_WEIGHTS, signal: "original", yieldScale: 4 };

export function isDefault(p: ExploreParams): boolean {
  return (
    p.signal === DEFAULT_EXPLORE.signal &&
    p.yieldScale === DEFAULT_EXPLORE.yieldScale &&
    COMPONENT_KEYS.every((k) => p.weights[k] === DEFAULT_WEIGHTS[k])
  );
}

export function exploreQuery(p: ExploreParams): string {
  const q = new URLSearchParams({ base: "original-v1", signal: p.signal, yield_scale: String(p.yieldScale) });
  for (const k of COMPONENT_KEYS) q.set(k, String(p.weights[k]));
  return q.toString();
}

export function gradeLabel(g: number | null): string {
  return g === null ? "unjudged" : ["0 irrelevant", "1 tangential", "2 supporting", "3 strong", "4 exceptional"][g];
}

// The arms a view compares: the cohort's, when one is set (`arms=` in the URL). The full list
// stays in `head.arms` for the cohort picker itself.
export function cohortArms<A extends { arm_id: string }>(head: { arms: A[]; cohort: string[] }): A[] {
  const keep = new Set(head.cohort);
  return head.arms.filter((a) => keep.has(a.arm_id));
}
