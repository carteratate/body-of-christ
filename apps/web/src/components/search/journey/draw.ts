import { FALLBACK_HEX, getCollectionMeta, hexToRgb } from "@/lib/collections";
import { sum, tally, type Arrived, type Counts, type LaneKind } from "./events";
import { layoutFor, radius, SEED, type Lane, type Layout, type LayoutOptions, type Size } from "./layout";
import { progress, smooth, type Plan } from "./schedule";

export interface JourneyLook {
  /** `solid` bubbles, or one point of light for every passage. */
  readonly bubbles: "solid" | "points";
  /** Keep each passage's collection visible once the bubbles have turned gold. */
  readonly origins: boolean;
  readonly widths: LayoutOptions["widths"];
  /** The gold stream of passages the AI named from memory. */
  readonly named: boolean;
  readonly words: "none" | "simple" | "all";
}
export interface Ink { readonly text: string; readonly muted: string; readonly ground: string; readonly font: string }

type Rgb = readonly [number, number, number];
const parse = (hex: string) => hexToRgb(hex).split(",").map(Number) as unknown as Rgb;
const GOLD = parse(FALLBACK_HEX);
const LIGHT_GOLD: Rgb = [232, 196, 104];
const colours = new Map<string, Rgb>();
function colourOf(key: string): Rgb {
  let rgb = colours.get(key);
  if (!rgb) colours.set(key, rgb = parse(getCollectionMeta(key)?.hex ?? FALLBACK_HEX));
  return rgb;
}
const rgba = (c: Rgb, alpha: number) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${alpha.toFixed(3)})`;
const lerp = (a: number, b: number, p: number) => a + (b - a) * p;
const mix = (a: Rgb, b: Rgb, p: number): Rgb => [lerp(a[0], b[0], p), lerp(a[1], b[1], p), lerp(a[2], b[2], p)];
/** The last part of a journey: a bubble fills as its funnel reaches it. */
const landing = (p: number) => smooth((p - 0.55) / 0.45);

/** Short names for the library bar, longest that fits. */
const NAMES: Record<string, readonly [string, string]> = {
  "bible": ["Bible", "BI"], "catechism": ["Catechism", "CA"], "church-fathers": ["Fathers", "CF"],
  "papal": ["Papal", "PD"], "summa": ["Summa", "ST"], "church-law": ["Law", "CL"],
  "theologians": ["Theology", "TS"], "councils": ["Councils", "CO"], "roman-curia": ["Curia", "RC"],
};

// ── One passage at a time (points of light) ─────────────────────────────────────

interface Point {
  column: number; colour: Rgb; lag: number;
  lane: number; inLane: number; laneSize: number;
  sent: number; pool: number; kept: number; shown: number; // place in each bubble, or -1
}
const TURN = Math.PI * (3 - Math.sqrt(5));
const scatter = (i: number) => (i * 0.6180339887 + 0.137) % 1;
const loose = (i: number) => { const t = Math.sin(i * 127.1 + 11.7) * 43758.5; return t - Math.floor(t); };

/** The server sends counts, not passages, so which point goes on is only a picture. */
function pointsFor(layout: Layout, seen: Arrived): Point[] {
  const { found, scored, pooled, rated, results } = seen;
  if (!found) return [];
  const shownBy = tally(results?.shown ?? []);
  const points: Point[] = [];
  layout.columns.forEach(({ key }, column) => {
    const own: Point[] = [];
    const base = { column, colour: colourOf(key), sent: -1, pool: -1, kept: -1, shown: -1 };
    found.collections[key]?.lanes.forEach(({ count }, lane) => {
      for (let i = 0; i < count; i++) own.push({ ...base, lag: 0, lane, inLane: i, laneSize: count });
    });
    own.forEach((p, i) => { p.lag = scatter(i * 7 + column); });
    own.sort((a, b) => a.lag - b.lag);
    const going = own.slice(0, scored?.sent[key] ?? 0);
    going.forEach((p, i) => { p.sent = i; });
    for (let i = 0; i < (pooled?.joined[key] ?? 0); i++) {
      const joined = { ...base, lag: scatter(i * 11 + column * 3), lane: -1, inLane: i, laneSize: 0 };
      own.push(joined);
      going.push(joined);
    }
    going.sort((a, b) => scatter(a.lag * 97) - scatter(b.lag * 97));
    if (pooled) going.forEach((p) => { p.pool = 0; });
    going.slice(0, rated?.kept[key] ?? 0).forEach((p) => { p.kept = 0; });
    going.slice(0, shownBy[key] ?? 0).forEach((p) => { p.shown = 0; });
    points.push(...own);
  });
  // Number the gold bubbles' places across collections, so the colours mingle.
  for (const stage of ["pool", "kept", "shown"] as const) {
    points.filter((p) => p[stage] === 0)
      .sort((a, b) => scatter(a.lag * 311 + a.column * 5) - scatter(b.lag * 311 + b.column * 5))
      .forEach((p, i) => { p[stage] = i; });
  }
  return points;
}

// ── The scene ───────────────────────────────────────────────────────────────────

/** What a frame needs that only changes when a step arrives or the page is resized. */
export interface Scene {
  readonly seen: Arrived;
  readonly look: JourneyLook;
  /** The picture as laid out before the sample passages, before counting, and after. A
   *  bubble glides between them, so nothing jumps when a step arrives. */
  readonly first: Layout; readonly split: Layout; readonly counted: Layout;
  readonly points: readonly Point[];
  readonly pool: Counts;
  readonly shown: Counts;
  readonly totals: { found: number; read: number; sent: number; pool: number; joined: number; kept: number; reads: number; shown: number };
}

export function sceneFor(size: Size, reserved: Size | null, seen: Arrived, look: JourneyLook): Scene | null {
  const options: LayoutOptions = { widths: look.widths, labels: look.words !== "none" };
  const first = layoutFor(size, reserved, { started: seen.started }, options);
  const split = layoutFor(size, reserved, { started: seen.started, imagined: seen.imagined }, options);
  const counted = layoutFor(size, reserved, seen, options);
  if (!first || !split || !counted) return null;
  const pool: Record<string, number> = {};
  for (const { key } of counted.columns) {
    pool[key] = (seen.scored?.sent[key] ?? 0) + (seen.pooled?.joined[key] ?? 0);
  }
  const found = Object.values(seen.found?.collections ?? {});
  const shown = tally(seen.results?.shown ?? []);
  return {
    seen, look, first, split, counted, pool, shown,
    points: look.bubbles === "points" ? pointsFor(counted, seen) : [],
    totals: {
      found: found.reduce((t, c) => t + c.found, 0), read: found.reduce((t, c) => t + c.read, 0),
      sent: sum(seen.scored?.sent ?? {}), pool: seen.pooled?.total ?? 0, joined: sum(seen.pooled?.joined ?? {}),
      kept: sum(seen.rated?.kept ?? {}), reads: sum(seen.shortlisted?.reads ?? {}),
      shown: seen.results?.shown.length ?? 0,
    },
  };
}

type Ctx = CanvasRenderingContext2D;

/** A funnel from a wide mouth to a bubble, drawn as far up as `p` has climbed. */
function funnel(
  ctx: Ctx, mouth: { x0: number; x1: number; y: number }, neck: { x: number; half: number; y: number },
  p: number, low: Rgb, high: Rgb, alpha: number,
) {
  if (p <= 0.002 || alpha <= 0.004) return;
  const rise = neck.y - mouth.y;
  const c1 = mouth.y + rise * 0.42;
  const c2 = mouth.y + rise * 0.5;
  // De Casteljau: the first `p` of each edge, so the front climbs without redrawing a clip.
  const edge = (from: number, to: number) => {
    const x01 = from, y01 = lerp(mouth.y, c1, p);
    const x12 = lerp(from, to, p), y12 = lerp(c1, c2, p);
    const x23 = to, y23 = lerp(c2, neck.y, p);
    const xa = lerp(x01, x12, p), ya = lerp(y01, y12, p);
    const xb = lerp(x12, x23, p), yb = lerp(y12, y23, p);
    return [x01, y01, xa, ya, lerp(xa, xb, p), lerp(ya, yb, p)] as const;
  };
  const a = edge(mouth.x0, neck.x - neck.half);
  const b = edge(mouth.x1, neck.x + neck.half);
  // While it climbs, its front is light fading out rather than a hard edge.
  const front = lerp(a[5], neck.y, smooth((p - 0.8) / 0.2));
  const fill = ctx.createLinearGradient(0, mouth.y, 0, front);
  const top = smooth((p - 0.8) / 0.2);
  fill.addColorStop(0, rgba(low, alpha * 0.3));
  fill.addColorStop(0.5, rgba(mix(low, high, 0.5 * p), alpha * 0.65));
  fill.addColorStop(1, rgba(high, alpha * top));
  ctx.fillStyle = fill;
  ctx.beginPath();
  ctx.moveTo(mouth.x0, mouth.y);
  ctx.bezierCurveTo(...a);
  ctx.lineTo(b[4], b[5]);
  ctx.bezierCurveTo(b[2], b[3], b[0], b[1], mouth.x1, mouth.y);
  ctx.closePath();
  ctx.fill();
}

function disc(ctx: Ctx, x: number, y: number, r: number) {
  ctx.beginPath();
  ctx.arc(x, y, Math.max(0, r), 0, Math.PI * 2);
}

/** Clears what is behind a see-through bubble, so its funnel ends at its rim. */
function under(ctx: Ctx, x: number, y: number, r: number, ground: string, alpha: number) {
  ctx.globalAlpha = alpha;
  ctx.fillStyle = ground;
  disc(ctx, x, y, r);
  ctx.fill();
  ctx.globalAlpha = 1;
}

function halo(ctx: Ctx, x: number, y: number, r: number, reach: number, alpha: number) {
  if (alpha <= 0.004 || r <= 0) return;
  const glow = ctx.createRadialGradient(x, y, r * 0.7, x, y, r + reach);
  glow.addColorStop(0, rgba(GOLD, alpha));
  glow.addColorStop(1, rgba(GOLD, 0));
  ctx.fillStyle = glow;
  disc(ctx, x, y, r + reach);
  ctx.fill();
}

/** Small lights drifting part of the way up, for as long as a step runs. They never arrive. */
function motes(
  ctx: Ctx, from: { x: number; y: number; spread: number }, to: { x: number; y: number },
  count: number, now: number, colour: Rgb, alpha: number, far: number, salt: number,
) {
  if (alpha <= 0.01) return;
  for (let i = 0; i < count; i++) {
    const t = (now * 0.32 + scatter(i + salt * 3)) % 1;
    const side = (loose(i * 3 + salt) - 0.5) * from.spread;
    const climbed = t * far;
    const inward = smooth(climbed * 1.4);
    ctx.fillStyle = rgba(colour, alpha * Math.sin(Math.PI * t));
    disc(ctx, lerp(from.x + side, to.x + side * 0.25, inward), lerp(from.y, to.y, climbed), 1.6);
    ctx.fill();
  }
}

const STYLE: Record<LaneKind, { fill: number; line: number }> = {
  question: { fill: 0.86, line: 0 }, imagined: { fill: 0.4, line: 0.85 }, keyword: { fill: 0.1, line: 0.95 },
};

/** `time`: picture time. `now`: real seconds, for idle movement only. `still`: reduced motion,
 *  where every shape is drawn in its finished place and only its opacity changes.
 *
 *  `base` holds everything up to the gold, `top` the gold. The AI steps are the long waits,
 *  and through them `base` does not move, so it is painted only when it changes (or when
 *  `fresh`). Returns whether `base` is now at rest. */
export function draw(base: Ctx, top: Ctx, fresh: boolean, scene: Scene, plan: Plan, time: number, now: number, ink: Ink, still: boolean): boolean {
  let ctx = base;
  const { look, seen, counted, first, split, totals } = scene;
  const { size, unit, columns, center, gold } = counted;
  const n = columns.length;
  const solid = look.bubbles === "solid";
  const p = (name: Parameters<typeof progress>[1], lag = 0) => progress(plan, name, time, still ? 0 : lag);
  const geo = (value: number) => (still ? (value > 0 ? 1 : 0) : value);
  const show = (value: number) => (still ? value : 1);
  const breathe = (amount: number, phase: number) => (still ? 1 : 1 + amount * Math.sin(now * 1.7 + phase));
  const lagOf = (i: number) => (n > 1 ? Math.abs(i - (n - 1) / 2) / ((n - 1) / 2) : 0);

  const grow = p("grow");
  const swell = p("swell");
  const gather = p("gather");
  const gild = p("gild");
  const weigh = p("weigh");
  const pick = p("pick");
  const atRest = gild === 1 && (weigh === 0 || weigh === 1);
  const early = 1 - 0.5 * gather;             // the searches, once their work is done
  const middle = 1 - 0.45 * weigh;            // each collection's best, likewise

  const poolR = radius(unit, totals.pool);

  // Where a search's bubble is now, and how big.
  const laneNow = (i: number, j: number, kinds: number): Lane & { r: number } => {
    const column = columns[i];
    const last = j === kinds - 1;
    const two = first.columns[i].lanes.before;
    const from = j === 0 ? two[0] : last ? two[1]
      : { x: (two[0].x + two[1].x) / 2, y: (two[0].y + two[1].y) / 2 };
    const a = seen.imagined ? split.columns[i].lanes.split[j] : (last ? two[1] : two[0]);
    const b = seen.found ? column.lanes.counted[j] : a;
    const s = geo(p("split"));
    const w = geo(p("swell", lagOf(i)));
    return {
      kind: a.kind, count: b.count,
      x: lerp(lerp(from.x, a.x, s), b.x, w), y: lerp(lerp(from.y, a.y, s), b.y, w),
      r: lerp(SEED, seen.found ? Math.max(b.count ? 1.4 : 0, radius(unit, b.count)) : SEED, w),
    };
  };
  const lanes = columns.map((_, i) => {
    const kinds = seen.imagined ? split.columns[i].lanes.split.length : 2;
    return Array.from({ length: kinds }, (_, j) => laneNow(i, j, kinds));
  });
  const barAt = columns.map((c) => {
    const width = lerp(counted.barHeight, c.bar.width, geo(grow));
    const middleX = lerp(c.seed, c.bar.x + c.bar.width / 2, geo(grow));
    return { x: middleX - width / 2, width, middle: middleX };
  });
  const climbOf = (kind: LaneKind, i: number) => p(kind === "keyword" ? "keyword" : "climb", lagOf(i));

  if (fresh || !atRest) {
  base.clearRect(0, 0, size.width, size.height);

  // ── Funnels: library to searches ──
  columns.forEach((c, i) => {
    const colour = colourOf(c.key);
    lanes[i].forEach((lane) => {
      const climb = climbOf(lane.kind, i);
      if (seen.found && lane.count === 0) return;
      funnel(ctx, { x0: barAt[i].x, x1: barAt[i].x + barAt[i].width, y: counted.barY + 1 },
        { x: lane.x, half: Math.max(0.8, lane.r * 0.72), y: lane.y },
        geo(climb), colour, colour, 0.3 * early * show(climb));
    });
    // While a search is out, lights keep setting off toward it.
    if (!still) {
      const waiting = grow * (1 - Math.min(...lanes[i].map((l) => climbOf(l.kind, i))));
      lanes[i].forEach((lane, j) => motes(
        ctx, { x: barAt[i].middle, y: counted.barY, spread: barAt[i].width * 0.8 }, lane,
        n > 4 ? 2 : 4, now, colour, 0.8 * waiting * (1 - climbOf(lane.kind, i)), 0.85, i * 7 + j * 3));
    }
  });

  // ── Funnels: searches to each collection's best ──
  const sentR = (i: number) => radius(unit, seen.scored?.sent[columns[i].key] ?? 0);
  if (seen.scored) columns.forEach((c, i) => {
    const sift = p("sift", lagOf(i));
    const colour = colourOf(c.key);
    lanes[i].forEach((lane) => lane.count > 0 && funnel(
      ctx, { x0: lane.x - lane.r * 0.9, x1: lane.x + lane.r * 0.9, y: lane.y },
      { x: c.sift, half: Math.max(0.8, sentR(i) * 0.75), y: counted.siftY },
      geo(sift), colour, colour, 0.27 * early * show(sift)));
  });
  else if (seen.found && !still) columns.forEach((c, i) => {
    lanes[i].forEach((lane, j) => motes(ctx, { ...lane, spread: lane.r }, { x: c.sift, y: counted.siftY },
      n > 4 ? 1 : 3, now, colourOf(c.key), 0.8 * swell, 0.8, i * 5 + j));
  });

  // ── Funnels: every collection into one ──
  if (seen.pooled) columns.forEach((c, i) => {
    const g = p("gather", lagOf(i));
    const r = sentR(i);
    const colour = colourOf(c.key);
    funnel(ctx, { x0: c.sift - r * 0.9, x1: c.sift + r * 0.9, y: counted.siftY },
      { x: center, half: Math.max(1, poolR * 0.5), y: gold.pool },
      geo(g), colour, mix(colour, GOLD, gild), 0.3 * middle * show(g));
  });

  // ── The library ──
  columns.forEach((c, i) => {
    const colour = colourOf(c.key);
    const appear = smooth((time - lagOf(i) * 0.15) / 0.3);
    ctx.fillStyle = rgba(colour, appear * (0.92 - 0.35 * gather));
    ctx.beginPath();
    const { x, width } = barAt[i];
    ctx.roundRect(x, counted.barY, Math.max(1, width), counted.barHeight, Math.min(counted.barHeight, width) / 2 * lerp(1, 0.5, grow));
    ctx.fill();
  });

  // ── The gold stream of named passages ──
  if (look.named) drawNamed(ctx, scene, { time, now, still, grow, gather: geo(p("gather")), gild, early });

  // ── The searches' bubbles ──
  columns.forEach((c, i) => {
    const colour = colourOf(c.key);
    lanes[i].forEach((lane, j) => {
      const back = climbOf(lane.kind, i);
      const waiting = smooth((time - 0.9) / 0.6);
      const r = lane.r * breathe(back < 1 || !seen.scored ? 0.05 : 0, i + j);
      const style = STYLE[lane.kind];
      if (back < 1 && waiting > 0) {
        ctx.strokeStyle = rgba(colour, 0.4 * waiting * (1 - back));
        ctx.lineWidth = 1;
        disc(ctx, lane.x, lane.y, r + (still ? 0 : 1 + Math.sin(now * 2.4 + i + j)));
        ctx.stroke();
      }
      const here = still ? back : landing(back);
      if (here <= 0 || r <= 0) return;
      under(ctx, lane.x, lane.y, r, ink.ground, here);
      ctx.fillStyle = rgba(colour, here * early * (solid || swell === 0 ? style.fill : 0.12));
      disc(ctx, lane.x, lane.y, r);
      ctx.fill();
      if (style.line || !solid) {
        ctx.strokeStyle = rgba(colour, here * early * (solid ? style.line : 0.55));
        ctx.lineWidth = r > 9 ? 1.5 : 1;
        disc(ctx, lane.x, lane.y, r - 0.5);
        ctx.stroke();
      }
    });
  });

  // ── Each collection's best, and their journey to the middle ──
  if (seen.scored) columns.forEach((c, i) => {
    const colour = colourOf(c.key);
    const sift = p("sift", lagOf(i));
    const r = sentR(i) * (still ? 1 : landing(sift)) * breathe(seen.pooled ? 0 : 0.05, i);
    const alpha = show(sift) * middle * (solid ? 0.88 - 0.4 * gather : 0.14);
    under(ctx, c.sift, counted.siftY, r, ink.ground, show(sift));
    ctx.fillStyle = rgba(colour, alpha);
    disc(ctx, c.sift, counted.siftY, r);
    ctx.fill();
    ctx.strokeStyle = rgba(colour, 0.85 * show(sift) * middle);
    ctx.lineWidth = 1;
    ctx.stroke();
    const g = p("gather", lagOf(i));
    if (solid && !still && g > 0 && g < 1) {
      const t = smooth(g);
      ctx.fillStyle = rgba(colour, 0.9 * (1 - smooth((g - 0.75) / 0.25)));
      disc(ctx, lerp(c.sift, center, smooth(t * 1.15)), lerp(counted.siftY, gold.pool, t), sentR(i));
      ctx.fill();
    }
  });

  }

  ctx = top;
  top.clearRect(0, 0, size.width, size.height);
  // ── Funnels: gold ──
  const keptR = radius(unit, totals.kept);
  const readsR = radius(unit, totals.reads);
  const shownR = radius(unit, totals.shown);
  funnel(ctx, { x0: center - poolR * 0.96, x1: center + poolR * 0.96, y: gold.pool },
    { x: center, half: keptR * 0.86, y: gold.kept }, geo(weigh), GOLD, GOLD, 0.42 * show(weigh));
  const from = totals.reads ? readsR : keptR;
  funnel(ctx, { x0: center - from, x1: center + from, y: gold.kept },
    { x: center, half: shownR * 0.8, y: gold.shown }, geo(pick), GOLD, LIGHT_GOLD, 0.6 * show(pick));

  // ── Gold ──
  const waitingOnLuna = gild * (1 - weigh);
  if (gather > 0) {
    const r = poolR * (still ? 1 : Math.sqrt(landing(gather))) * breathe(0.022 * waitingOnLuna, 0);
    if (waitingOnLuna > 0 && !still) for (const phase of [0, 0.5]) {
      const t = (now * 0.36 + phase) % 1;
      ctx.strokeStyle = rgba(GOLD, 0.42 * (1 - t) * waitingOnLuna);
      ctx.lineWidth = 1.2;
      disc(ctx, center, gold.pool, r + t * Math.min(26, unit * 6));
      ctx.stroke();
    }
    halo(ctx, center, gold.pool, r, 10 + unit * 5, show(gather) * (0.12 * gild + 0.4 * Math.sin(Math.PI * gild)));
    under(ctx, center, gold.pool, r, ink.ground, show(gather));
    collectionsDisc(ctx, scene, r, gold.pool, show(gather) * (solid ? 0.95 : 0.2) * (1 - smooth((gild - 0.8) / 0.2)));
    goldDisc(ctx, center, gold.pool, r * (still ? 1 : Math.sqrt(gild)), (solid ? 1 : 0.18) * (still ? gild : 1) * (1 - 0.35 * weigh));
    if (look.origins) origins(ctx, scene.pool, center, gold.pool, r, gild, columns.map((c) => c.key));
    if (!still) motes(ctx, { x: center, y: gold.pool - poolR, spread: poolR }, { x: center, y: gold.kept },
      7, now, GOLD, 0.95 * waitingOnLuna, 0.9, 3);
  }
  const waitingOnTerra = smooth((weigh - 0.6) / 0.4) * (1 - pick);
  if (weigh > 0) {
    const r = keptR * (still ? 1 : landing(weigh)) * breathe(0.02 * waitingOnTerra, 1);
    halo(ctx, center, gold.kept, r, 8 + unit * 4, 0.16 * show(weigh));
    // Those that could help, then, inside, the best of them being read together.
    const inner = p("shortlist");
    under(ctx, center, gold.kept, r, ink.ground, show(weigh));
    goldDisc(ctx, center, gold.kept, r, show(weigh) * (solid ? 0.95 - 0.5 * inner : 0.18));
    if (totals.reads && inner > 0) {
      const ri = lerp(r, readsR, geo(inner)) * breathe(0.03 * waitingOnTerra, 2);
      goldDisc(ctx, center, gold.kept, ri, show(inner) * (solid ? 1 : 0.16));
    }
    if (look.origins && seen.rated) origins(ctx, seen.rated.kept, center, gold.kept, r, landing(weigh), columns.map((c) => c.key));
    if (!still) motes(ctx, { x: center, y: gold.kept - readsR, spread: readsR }, { x: center, y: gold.shown },
      5, now, GOLD, 0.95 * waitingOnTerra, 0.9, 8);
  }
  if (pick > 0) {
    const r = shownR * (still ? 1 : landing(pick));
    const line = p("line");
    ctx.strokeStyle = rgba(GOLD, show(line));
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(center, gold.shown - r);
    ctx.lineTo(center, lerp(gold.shown - r, 0, geo(line)));
    ctx.stroke();
    halo(ctx, center, gold.shown, r, 14 + unit * 5, 0.42 * pick);
    under(ctx, center, gold.shown, r, ink.ground, show(pick));
    goldDisc(ctx, center, gold.shown, r, show(pick) * (solid ? 1 : 0.3), true);
    if (look.origins) origins(ctx, scene.shown, center, gold.shown, r, landing(pick), columns.map((c) => c.key));
  }

  if (!solid) drawPoints(ctx, scene, lanes, (name, lag) => p(name, lag), still, gild, early);
  if (look.words !== "none") {
    const at = { grow, swell, sift: p("sift"), gather, weigh, pick, middle, shortlist: p("shortlist") };
    if (fresh || !atRest) labels(base, scene, ink, lanes, barAt, at);
    goldLabels(top, scene, ink, at);
  }
  return atRest;
}

function goldDisc(ctx: Ctx, x: number, y: number, r: number, alpha: number, bright = false) {
  if (r <= 0.2 || alpha <= 0.004) return;
  const fill = ctx.createRadialGradient(x - r * 0.25, y - r * 0.35, r * 0.05, x, y, r);
  fill.addColorStop(0, rgba(bright ? mix(LIGHT_GOLD, [255, 255, 255], 0.25) : LIGHT_GOLD, alpha));
  fill.addColorStop(1, rgba(GOLD, alpha));
  ctx.fillStyle = fill;
  disc(ctx, x, y, r);
  ctx.fill();
}

/** Every collection's colour in one bubble, each as much of it as its passages, before gold. */
function collectionsDisc(ctx: Ctx, scene: Scene, r: number, y: number, alpha: number) {
  const { center, columns } = scene.counted;
  const total = scene.totals.pool;
  if (r <= 0 || !total) return;
  if (ctx.createConicGradient && columns.length > 1) {
    const fill = ctx.createConicGradient(Math.PI / 2, center, y);
    let turned = 0;
    for (const { key } of columns) {
      const share = scene.pool[key] / total;
      fill.addColorStop(Math.min(1, turned + share * 0.2), rgba(colourOf(key), alpha));
      fill.addColorStop(Math.min(1, turned + share * 0.8), rgba(colourOf(key), alpha));
      turned += share;
    }
    ctx.fillStyle = fill;
  } else ctx.fillStyle = rgba(colourOf(columns[0].key), alpha);
  disc(ctx, center, y, r);
  ctx.fill();
}

/** A ring around a gold bubble: which collections its passages came from, by share. */
function origins(ctx: Ctx, counts: Counts, x: number, y: number, r: number, alpha: number, order: string[]) {
  const total = sum(counts);
  if (!total || r <= 0 || alpha <= 0) return;
  const width = Math.max(2.5, Math.min(5, r * 0.16));
  const present = order.filter((key) => counts[key]);
  const gap = present.length > 1 ? Math.min(0.09, 2 / r) : 0;
  let angle = -Math.PI / 2;
  ctx.lineWidth = width;
  for (const key of present) {
    const sweep = (counts[key] / total) * Math.PI * 2;
    ctx.strokeStyle = rgba(colourOf(key), alpha);
    ctx.beginPath();
    ctx.arc(x, y, r + 2.5 + width / 2, angle + gap / 2, angle + Math.max(gap, sweep) - gap / 2);
    ctx.stroke();
    angle += sweep;
  }
}

function drawNamed(
  ctx: Ctx, scene: Scene,
  at: { time: number; now: number; still: boolean; grow: number; gather: number; gild: number; early: number },
) {
  const { seen, counted, split, totals } = scene;
  if (seen.pooled && !totals.joined && !seen.named) return;
  const s = seen.found ? smooth((at.time - (seen.found.at + 0.1)) / 0.7) : 0;
  const spot = { x: lerp(split.named.x, counted.named.x, at.still && s > 0 ? 1 : s), y: lerp(split.named.y, counted.named.y, at.still && s > 0 ? 1 : s) };
  const foot = { x: Math.min(counted.columns[0].bar.x + 5, spot.x), y: counted.barY };
  const known = seen.named ? smooth((at.time - Math.max(1.4, seen.named.at)) / 0.9) : 0;
  const none = seen.pooled && !totals.joined ? at.gather : 0; // all of them were already found
  const visible = smooth((at.time - 1.2) / 0.8) * (1 - none);
  if (visible <= 0) return;

  // Asked at once, answered later: a faint thread until the names are in, then a firm one.
  const reach = at.still ? 1 : Math.max(known, 0.001);
  const path = (upTo: number) => {
    ctx.beginPath();
    ctx.moveTo(foot.x, foot.y);
    // Straight up the edge past the searches, then in.
    const x = lerp(foot.x, spot.x, upTo * upTo * upTo);
    ctx.bezierCurveTo(foot.x, lerp(foot.y, spot.y, 0.85 * upTo), x, lerp(foot.y, spot.y, 0.75 * upTo), x, lerp(foot.y, spot.y, upTo));
    ctx.stroke();
  };
  ctx.lineWidth = 1.2;
  if (known < 1) {
    ctx.setLineDash([2, 6]);
    ctx.lineDashOffset = at.still ? 0 : -at.now * 9;
    ctx.strokeStyle = rgba(GOLD, 0.5 * visible * (1 - known));
    path(1);
    ctx.setLineDash([]);
  }
  ctx.strokeStyle = rgba(GOLD, 0.75 * at.early * visible * (at.still ? known : 1));
  if (known > 0) path(reach);

  // Then around Cohere and into the gold bubble.
  const goal = { x: counted.center, y: counted.gold.pool };
  const c1 = { x: spot.x, y: lerp(spot.y, goal.y, 0.9) };
  const c2 = { x: lerp(spot.x, goal.x, 0.35), y: goal.y };
  const along = (t: number) => {
    const u = 1 - t;
    return {
      x: u * u * u * spot.x + 3 * u * u * t * c1.x + 3 * u * t * t * c2.x + t * t * t * goal.x,
      y: u * u * u * spot.y + 3 * u * u * t * c1.y + 3 * u * t * t * c2.y + t * t * t * goal.y,
    };
  };
  const joined = radius(counted.unit, totals.joined);
  if (totals.joined && at.gather > 0) {
    ctx.strokeStyle = rgba(GOLD, 0.6 * at.early * (at.still ? at.gather : 1));
    ctx.lineWidth = Math.max(1.4, joined * 0.5);
    ctx.beginPath();
    ctx.moveTo(spot.x, spot.y);
    for (let i = 1; i <= 24; i++) {
      const q = along((i / 24) * at.gather);
      ctx.lineTo(q.x, q.y);
    }
    ctx.stroke();
  }
  const here = totals.joined ? along(at.still ? 0 : at.gather) : spot;
  const fade = totals.joined && !at.still ? 1 - smooth((at.gather - 0.8) / 0.2) : 1;
  const r = totals.joined ? Math.max(SEED, joined) : SEED;
  const beat = at.still ? 1 : 1 + 0.12 * Math.sin(at.now * 2.2);
  halo(ctx, here.x, here.y, r, 7, 0.4 * known * visible * fade * at.early);
  ctx.fillStyle = rgba(GOLD, known * visible * fade);
  disc(ctx, here.x, here.y, r * (at.gather > 0 ? 1 : beat));
  ctx.fill();
  if (known < 1) {
    ctx.strokeStyle = rgba(GOLD, 0.6 * visible * (1 - known));
    ctx.lineWidth = 1;
    disc(ctx, spot.x, spot.y, (SEED + 1) * beat);
    ctx.stroke();
  }
}

function drawPoints(
  ctx: Ctx, scene: Scene, lanes: (Lane & { r: number })[][],
  p: (name: "swell" | "sift" | "gather" | "weigh" | "pick", lag: number) => number,
  still: boolean, gild: number, early: number,
) {
  const { counted, seen, points, look } = scene;
  const { unit, gold, center } = counted;
  const size = Math.max(0.8, unit * 0.56);
  // Batches of one colour each: a path per colour is far cheaper than one per point.
  const batches = new Map<string, number[]>();
  for (const point of points) {
    const column = counted.columns[point.column];
    const lag = point.lag;
    const put = (i: number) => {
      const reach = unit * Math.sqrt(i + 0.5);
      return { x: Math.cos(i * TURN) * reach, y: Math.sin(i * TURN) * reach };
    };
    let x: number, y: number, alpha = 1, gilded = 0;
    if (point.lane >= 0) {
      const lane = lanes[point.column][point.lane];
      const own = put(point.inLane);
      const grown = lane.r / Math.max(1, radius(unit, point.laneSize));
      x = lane.x + own.x * grown;
      y = lane.y + own.y * grown;
      alpha = p("swell", 0) * (point.inLane % 3 === 0 ? 1 : 0.85);
    } else {
      x = counted.named.x;
      y = counted.named.y;
      alpha = p("gather", 0) > 0 ? 1 : 0;
    }
    const step = (name: "sift" | "gather" | "weigh" | "pick", place: number, atX: number, atY: number, over: boolean) => {
      const t = p(name, lag);
      if (t <= 0) return false;
      if (place < 0) { // left behind here
        if (over) alpha *= 1 - 0.72 * t;
        return false;
      }
      const own = put(place);
      const q = still ? 1 : t;
      x = lerp(x, atX + own.x, 1 - (1 - q) * (1 - q));
      y = lerp(y, atY + own.y, q);
      return true;
    };
    let on = point.lane < 0 || step("sift", point.sent, column.sift, counted.siftY, Boolean(seen.scored));
    if (on) on = step("gather", point.pool, center, gold.pool, Boolean(seen.pooled));
    if (on) {
      gilded = look.origins ? 0 : gild;
      on = step("weigh", point.kept, center, gold.kept, Boolean(seen.rated));
    } else alpha *= early;
    if (on) step("pick", point.shown, center, gold.shown, Boolean(seen.results));
    if (alpha <= 0.02) continue;
    const colour = rgba(mix(point.colour, LIGHT_GOLD, Math.round(gilded * 12) / 12), Math.round(alpha * 10) / 10);
    const batch = batches.get(colour);
    if (batch) batch.push(x, y); else batches.set(colour, [x, y]);
  }
  for (const [colour, spots] of batches) {
    ctx.fillStyle = colour;
    ctx.beginPath();
    for (let i = 0; i < spots.length; i += 2) {
      ctx.moveTo(spots[i] + size, spots[i + 1]);
      ctx.arc(spots[i], spots[i + 1], size, 0, Math.PI * 2);
    }
    ctx.fill();
  }
}

type LabelProgress = Record<"grow" | "swell" | "sift" | "gather" | "weigh" | "pick" | "middle" | "shortlist", number>;

function writer(ctx: Ctx, ink: Ink) {
  ctx.textBaseline = "middle";
  return (text: string, x: number, y: number, px: number, colour: string, alpha: number, align: CanvasTextAlign = "center", weight = 500) => {
    if (alpha <= 0.01) return;
    ctx.globalAlpha = Math.min(1, alpha);
    ctx.font = `${weight} ${px}px ${ink.font}`;
    ctx.textAlign = align;
    ctx.fillStyle = colour;
    ctx.fillText(text, x, y);
    ctx.globalAlpha = 1;
  };
}

function labels(
  ctx: Ctx, scene: Scene, ink: Ink, lanes: (Lane & { r: number })[][],
  barAt: { x: number; width: number; middle: number }[],
  at: LabelProgress,
) {
  const { counted, seen, totals, look } = scene;
  const { columns, unit, size } = counted;
  const all = look.words === "all";
  const wide = size.width >= 700;
  const write = writer(ctx, ink);

  const named = smooth((at.grow - 0.6) / 0.4);
  columns.forEach((c, i) => {
    const px = wide ? 11.5 : 10;
    ctx.font = `500 ${px}px ${ink.font}`;
    const [short, initials] = NAMES[c.key] ?? [c.key, c.key.slice(0, 2).toUpperCase()];
    const full = getCollectionMeta(c.key)?.label ?? short;
    const millions = `${full} · ${words(c.words)}`;
    const name = [...(all || columns.length < 4 ? [millions] : []), full, short, initials]
      .find((text) => ctx.measureText(text).width <= c.bar.width - 1);
    write(name ?? initials, barAt[i].middle, counted.barY + counted.barHeight + 10, px, ink.muted, named);
  });

  columns.forEach((c, i) => lanes[i].forEach((lane) => {
    if (look.bubbles === "points" || !seen.found || lane.r < (all ? 6.5 : 10) || (!all && columns.length > 3)) return;
    const px = Math.min(15, Math.max(8, lane.r * 0.78));
    write(String(lane.count), lane.x, lane.y + 0.5, px, lane.kind === "question" && at.gather < 0.5 ? ink.ground : ink.text, at.swell * (1 - 0.45 * at.gather), "center", 600);
  }));

  if (seen.scored) {
    const r = radius(unit, Math.max(...Object.values(seen.scored.sent), 1));
    const alpha = smooth((at.sift - 0.7) / 0.3) * at.middle;
    if (look.bubbles === "solid" && (all || columns.length <= 3)) columns.forEach((c) => {
      const sent = seen.scored?.sent[c.key] ?? 0;
      if (radius(unit, sent) >= 7) write(String(sent), c.sift, counted.siftY + 0.5, Math.min(14, r * 0.85), at.gather < 0.5 ? ink.ground : ink.text, alpha * (1 - 0.3 * at.gather), "center", 600);
    });
    const last = columns[columns.length - 1].sift + r + 10;
    if (all) {
      const px = wide ? 12 : 10.5;
      ctx.font = `500 ${px}px ${ink.font}`;
      const note = [`Cohere sends ${totals.sent}`, `${totals.sent} sent`].find((t) => last + ctx.measureText(t).width < size.width - 6);
      if (note) write(note, last, counted.siftY, px, ink.muted, alpha, "left");
    }
  }

}

function goldLabels(ctx: Ctx, scene: Scene, ink: Ink, at: LabelProgress) {
  const { counted, seen, totals, look } = scene;
  const { center, gold, unit, size } = counted;
  const all = look.words === "all";
  const wide = size.width >= 700;
  const write = writer(ctx, ink);
  const beside = (count: number, note: string, detail: string, y: number, r: number, alpha: number, past: number) => {
    const x = center + r + (look.origins ? 18 : 13);
    // On a short screen the three gold bubbles sit close: one line each, or only the newest.
    const room = Math.min(gold.pool - gold.kept, gold.kept - gold.shown);
    const fade = alpha * (1 - (room < 15 ? 1 : 0.4) * past);
    if (room < 36) {
      ctx.font = `600 13px ${ink.font}`;
      const across = ctx.measureText(String(count)).width;
      write(String(count), x, y, 13, ink.text, fade, "left", 600);
      write(all ? detail : note, x + across + 5, y, 11, ink.muted, fade, "left");
      return;
    }
    const px = wide ? 22 : 18;
    write(String(count), x, y - (wide ? 7 : 6), px, ink.text, fade, "left", 600);
    write(all ? detail : note, x, y + (wide ? 12 : 10), wide ? 12.5 : 11, ink.muted, fade, "left");
  };
  if (seen.pooled) beside(totals.pool, "compared", "Luna rates these", gold.pool, radius(unit, totals.pool), smooth((at.gather - 0.7) / 0.3), at.weigh);
  if (seen.rated) beside(totals.kept, "could help", at.shortlist > 0 ? `kept; Terra reads ${totals.reads}` : "kept by Luna", gold.kept, radius(unit, totals.kept), smooth((at.weigh - 0.6) / 0.4), at.pick);
  if (seen.results) beside(totals.shown, "to read", "chosen by Terra", gold.shown, radius(unit, totals.shown), smooth((at.pick - 0.4) / 0.6), 0);
}

export function words(count: number): string {
  return count >= 950_000 ? `${(count / 1e6).toFixed(1)} million words` : `${Math.round(count / 1000)},000 words`;
}
