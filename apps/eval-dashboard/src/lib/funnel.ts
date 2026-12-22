// The question page's funnel: words and geometry (services/api/theoeval/funnel.py counts it).
import type { FunnelCounts, FunnelPart, FunnelPath, FunnelReason, GradeHistogram } from "./types";
import { DECISION, pathName, reasonText } from "./plain";

// Each part of the funnel, in a reader's words.
export const PART_TEXT: Record<string, { name: string; help: string }> = {
  merge: {
    name: "Lists merged (RRF)",
    help:
      "The searches' lists are combined into one ranking per collection (RRF). A passage several searches found " +
      "counts once and moves up. Passages the reader may not see are removed here.",
  },
  shortlist: {
    name: "Sent to Cohere",
    help: "Only the top of each collection's merged list is sent to Cohere, to keep its cost down.",
  },
  cohere: {
    name: "Cohere rerank",
    help: "Cohere scores each passage against the question and reorders them. Only the best few per collection go on.",
  },
  seats: {
    name: "Top few kept",
    help: "This setup has no Cohere rerank, so the top few of each collection's merged list go straight on.",
  },
  named: { name: "AI-named passages added", help: "Passages an AI named outright join the search here." },
  ai: {
    name: "AI final pick",
    help:
      "An AI model reads what is left from every collection together and chooses the cards, in order. Near-copies " +
      "of a chosen passage are dropped too. The AI gives no reason for what it leaves out.",
  },
  limits: {
    name: "Final limits",
    help: "The last rules: at most a few cards from one source, and the number of cards asked for per collection.",
  },
  shown: { name: "Cards shown", help: "What the reader saw." },
};

export function partName(key: string): string {
  if (key === "corpus") return "Whole collection";
  if (key === "path:citations") return "AI-named passages";
  if (key.startsWith("path:")) return pathName(key.slice(5)) + (key.startsWith("path:hyde") ? " (HyDE)" : "");
  return PART_TEXT[key]?.name ?? key;
}

export function partHelp(key: string): string {
  const label = key.replace(/^path:/, "");
  if (label === "query") return "Finds passages whose meaning is close to the question.";
  if (label === "fts") return "Finds passages that contain the question's words.";
  if (label.startsWith("hyde"))
    return "HyDE: an AI writes a short sample answer, and this finds passages that read like it.";
  return PART_TEXT[label]?.help ?? "";
}

// Why a passage was cut, without the numbers that differ from passage to passage, so that cuts
// made for one reason are counted together.
export function why(r: { decision: string; reason: string | null }): string {
  if (r.decision === "unrecorded") return "no reason recorded";
  if (r.decision === "merged" && !r.reason) return DECISION.merged;
  const past = /^(?:Cohere )?rank \d+ in \S+ is past the .+ of (\d+)$/.exec(r.reason ?? "");
  if (past) return `past the top ${past[1]} of its collection`;
  return reasonText(r.reason) ?? DECISION[r.decision] ?? r.decision;
}

export function groupReasons(rs: FunnelReason[]): { text: string; stage: string | null; count: number }[] {
  const out = new Map<string, { text: string; stage: string | null; count: number }>();
  for (const r of rs) {
    const text = why(r);
    const k = `${r.stage}|${text}`;
    const was = out.get(k);
    if (was) was.count += r.count;
    // The runner records the AI's refusals at the duplicate check; naming that step would mislead.
    else out.set(k, { text, stage: r.reason === "below_include_floor" ? null : r.stage, count: r.count });
  }
  return [...out.values()].sort((a, b) => b.count - a.count);
}

const TITLE: Record<string, string> = {
  bible: "Bible",
  catechism: "Catechism",
  summa: "Summa",
  papal: "Papal documents",
  councils: "Councils",
  "church-fathers": "Church Fathers",
  theologians: "Theologians",
  "church-law": "Church law",
  "roman-curia": "Roman Curia",
};

export function collectionTitle(c: string): string {
  return TITLE[c] ?? c;
}

export const WIDTH = 100; // the drawing's width; the page stretches it
// The widest thing a search found takes this much of it, so the drop from the whole collection
// is always seen as a drop. That drop is not to scale: true to scale it would be invisible.
const FOUND = 72;
const GAP = 2;
const MIN = 1.2; // a count above zero is always visible

export type Span = { x: number; w: number };
export type Slice = Span & { grade: keyof GradeHistogram };

const GRADES: (keyof GradeHistogram)[] = ["4", "3", "2", "1", "0", "unjudged"];

const finds = (f: FunnelCounts) => f.paths.reduce((n, p) => n + p.out, 0);

// The count drawn widest: the most any one row holds. The collections of one search
// share it, so their funnels can be compared by eye.
export function scaleOf(fs: FunnelCounts[]): number {
  return Math.max(1, ...fs.map((f) => Math.max(finds(f), ...f.parts.map((p) => p.out))));
}

export function bar(n: number, scale: number): Span {
  const w = n === 0 ? 0 : Math.max(MIN, (n / scale) * FOUND);
  return { x: (WIDTH - w) / 2, w };
}

// The searches side by side, centred, each as wide as what it found.
export function lanes(paths: FunnelPath[], scale: number): Span[] {
  const gaps = GAP * Math.max(0, paths.length - 1);
  const ws = paths.map((p) => (p.out === 0 ? 0 : Math.max(MIN, (p.out / scale) * (FOUND - gaps))));
  let x = (WIDTH - gaps - ws.reduce((a, b) => a + b, 0)) / 2;
  return ws.map((w) => {
    const s = { x, w };
    x += w + GAP;
    return s;
  });
}

// A bar divided by grade, best first.
export function slices(at: Span, h: GradeHistogram): Slice[] {
  const total = GRADES.reduce((n, g) => n + h[g], 0);
  let x = at.x;
  return GRADES.filter((g) => h[g] > 0).map((g) => {
    const w = (h[g] / total) * at.w;
    const s = { x, w, grade: g };
    x += w;
    return s;
  });
}

export function band(top: Span, bottom: Span, h: number): string {
  return `${top.x},0 ${top.x + top.w},0 ${bottom.x + bottom.w},${h} ${bottom.x},${h}`;
}

export function percent(n: number, of: number): string {
  if (of === 0) return "—";
  const p = (100 * n) / of;
  if (n === 0) return "0%";
  if (p < 0.01) return "under 0.01%";
  return p < 1 ? `${p.toFixed(2)}%` : n < of && p > 99.5 ? "99%" : `${Math.round(p)}%`;
}

// Under a part's count: how much of what came in went on.
export function keptLine(p: FunnelPart): string {
  if (p.came_in === 0 && p.added === 0) return "nothing left";
  if (p.added > 0) return p.came_in ? `${p.added} added` : "added here";
  return p.cut === 0 ? "all kept" : `${percent(p.out, p.came_in)} kept`;
}
