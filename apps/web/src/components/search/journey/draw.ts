import { FALLBACK_HEX, getCollectionMeta, hexToRgb } from "@/lib/collections";
import { countsInPlace, estimateFor } from "./estimate";
import { sum, type Arrived } from "./events";
import { layoutFor, radius, type Layout, type LayoutOptions, type Size } from "./layout";
import { progress, settled, smooth, type Plan, type StageName } from "./schedule";

export interface JourneyLook {
  readonly widths: LayoutOptions["widths"];
  /** The numbers, the collection names and the line at the bottom. */
  readonly words: boolean;
}
export interface Ink { readonly text: string; readonly muted: string; readonly ground: string; /** For numbers on a coloured bubble. */ readonly onColour: string; readonly font: string }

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
/** A bubble fills as its funnel reaches it. */
const landing = (p: number) => smooth((p - 0.86) / 0.14);

/** Short names for the library bar, where the full one does not fit. */
const SHORT: Record<string, string> = {
  "church-fathers": "Fathers", "papal": "Papal", "summa": "Summa", "church-law": "Law",
  "theologians": "Theology", "roman-curia": "Curia",
};

/** What a frame needs that only changes when a step arrives or the page is resized. */
export interface Scene {
  readonly seen: Arrived;
  readonly look: JourneyLook;
  readonly layout: Layout;
  /** Each bubble's usual size, and its real one once known. */
  readonly lanes: readonly (readonly (number | null)[])[];
  readonly sent: { readonly usual: number; readonly real: readonly (number | null)[] };
  readonly joined: Sized; readonly pool: Sized; readonly kept: Sized; readonly shown: Sized;
}
interface Sized { readonly usual: number; readonly real: number | null }

export function sceneFor(size: Size, reserved: Size | null, seen: Arrived, look: JourneyLook): Scene | null {
  const layout = seen.started ? layoutFor(size, reserved, seen.started.collections, look) : null;
  if (!layout) return null;
  const { columns } = layout;
  const usual = estimateFor(columns.length);
  return {
    seen, look, layout,
    lanes: columns.map(({ key, lanes }) => {
      const found = seen.found?.collections[key];
      return found ? countsInPlace(lanes, found.lanes) : lanes.map(() => null);
    }),
    sent: { usual: usual.sent, real: columns.map(({ key }) => (seen.scored ? seen.scored.sent[key] ?? 0 : null)) },
    joined: { usual: usual.joined, real: seen.pooled ? sum(seen.pooled.joined) : null },
    pool: { usual: usual.pool, real: seen.pooled?.total ?? null },
    kept: { usual: usual.kept, real: seen.rated ? sum(seen.rated.kept) : null },
    shown: { usual: usual.shown, real: seen.results?.shown.length ?? null },
  };
}

type Ctx = CanvasRenderingContext2D;

/** Where along a funnel's edge a height is reached, so its front climbs as steadily as `p`. */
const ALONG = Array.from({ length: 101 }, (_, i) => {
  let low = 0, high = 1;
  for (let n = 0; n < 20; n++) {
    const t = (low + high) / 2, u = 1 - t;
    if (3 * u * u * t * 0.42 + 3 * u * t * t * 0.5 + t ** 3 < i / 100) low = t; else high = t;
  }
  return high;
});
const along = (height: number) => {
  const at = Math.min(99.999, height * 100);
  return lerp(ALONG[at | 0], ALONG[(at | 0) + 1], at % 1);
};

/** A funnel from a wide mouth to a bubble, drawn as far up as `p` has climbed. Several from
 *  one mouth climb as one and part near the top. */
function funnel(
  ctx: Ctx, mouth: { x0: number; x1: number; y: number }, neck: { x: number; half: number; y: number },
  height: number, low: Rgb, high: Rgb, alpha: number,
) {
  if (height <= 0.002 || alpha <= 0.004) return;
  const p = along(height);
  const rise = neck.y - mouth.y;
  const c1 = mouth.y + rise * 0.42;
  const c2 = mouth.y + rise * 0.5;
  // De Casteljau: the first `p` of each edge, so the front climbs without redrawing a clip.
  const edge = (from: number, to: number) => {
    const y01 = lerp(mouth.y, c1, p);
    const x12 = lerp(from, to, p), y12 = lerp(c1, c2, p);
    const y23 = lerp(c2, neck.y, p);
    const xa = lerp(from, x12, p), ya = lerp(y01, y12, p);
    const xb = lerp(x12, to, p), yb = lerp(y12, y23, p);
    return [from, y01, xa, ya, lerp(xa, xb, p), lerp(ya, yb, p)] as const;
  };
  const a = edge(mouth.x0, neck.x - neck.half);
  const b = edge(mouth.x1, neck.x + neck.half);
  // While it climbs, its front is light fading out rather than a hard edge.
  const landed = smooth((height - 0.8) / 0.2);
  const fill = ctx.createLinearGradient(0, mouth.y, 0, a[5]);
  const body = (t: number) => rgba(mix(low, high, t * height), alpha * (0.3 + 0.7 * t * height));
  const fade = Math.min(0.5, 0.22 / height);
  fill.addColorStop(0, body(0));
  fill.addColorStop(0.5, body(0.5));
  fill.addColorStop(1 - fade, body(1 - fade));
  fill.addColorStop(1, rgba(mix(low, high, height), alpha * height * landed));
  ctx.fillStyle = fill;
  ctx.beginPath();
  ctx.moveTo(mouth.x0, mouth.y);
  ctx.bezierCurveTo(...a);
  ctx.lineTo(b[4], b[5]);
  ctx.bezierCurveTo(b[2], b[3], b[0], b[1], mouth.x1, mouth.y);
  ctx.closePath();
  ctx.fill();
}

function disc(ctx: Ctx, x: number, y: number, r: number, fill: string | CanvasGradient) {
  if (r <= 0.1) return;
  ctx.fillStyle = fill;
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fill();
}

/** A bubble over its own funnel, which must not show through it. */
function bubble(ctx: Ctx, x: number, y: number, r: number, colour: Rgb, alpha: number, ground: string, appear: number) {
  ctx.globalAlpha = appear;
  disc(ctx, x, y, r, ground);
  disc(ctx, x, y, r, rgba(colour, alpha));
  ctx.globalAlpha = 1;
}

function gold(ctx: Ctx, x: number, y: number, r: number, alpha: number, glow: number, ground: string, appear: number, bright = 0) {
  if (r <= 0.2 || appear <= 0) return;
  const reach = r * 1.35 + Math.min(6, r / 2);
  const light = ctx.createRadialGradient(x, y, r * 0.7, x, y, reach);
  light.addColorStop(0, rgba(GOLD, glow * appear));
  light.addColorStop(1, rgba(GOLD, 0));
  disc(ctx, x, y, reach, light);
  ctx.globalAlpha = appear;
  disc(ctx, x, y, r, ground);
  const fill = ctx.createRadialGradient(x - r * 0.25, y - r * 0.35, r * 0.05, x, y, r);
  fill.addColorStop(0, rgba(mix(LIGHT_GOLD, [255, 255, 255], bright), alpha));
  fill.addColorStop(1, rgba(GOLD, alpha));
  disc(ctx, x, y, r, fill);
  ctx.globalAlpha = 1;
}

/** `time`: picture time. `now`: real seconds, for the glow that shows a step still running.
 *  `still`: reduced motion, where every shape is drawn in its place and only fades in.
 *
 *  `base` holds everything up to the gold, `top` the gold. The AI steps are the long waits,
 *  and through them `base` does not move, so it is painted only when it changes (or when
 *  `fresh`). Returns whether `base` is now at rest. */
export function draw(base: Ctx, top: Ctx, fresh: boolean, scene: Scene, plan: Plan, time: number, now: number, ink: Ink, still: boolean): boolean {
  const { look, layout } = scene;
  const { size, unit, columns, center } = layout;
  const at = (name: StageName) => progress(plan, name, time);
  const geo = (p: number) => (still ? (p > 0 ? 1 : 0) : p);
  const show = (p: number) => (still ? p : 1);
  const land = (p: number) => (still ? (p > 0 ? 1 : 0) : landing(p));
  /** A radius on its way from the usual size to the real one. */
  const sized = (usual: number, real: number | null, name: StageName) => {
    const target = radius(unit, real ?? usual);
    return lerp(radius(unit, usual), target, still ? 1 : settled(plan, name, time));
  };
  const open = at("open"), rise = at("rise"), sift = at("sift"), gather = at("gather"), weigh = at("weigh"), pick = at("pick"), line = at("line");
  const atRest = gather === 1;
  const climb = { question: at("quick"), keyword: at("keyword"), imagined: rise };

  if (fresh || !atRest) {
    const ctx = base;
    ctx.clearRect(0, 0, size.width, size.height);
    // What has done its work steps back.
    const early = 1 - 0.5 * gather;
    const middle = 1 - 0.35 * gather;

    const bars = columns.map((c) => {
      const width = lerp(layout.barHeight, c.bar.width, geo(open));
      const middleX = lerp(c.seed, c.bar.x + c.bar.width / 2, geo(open));
      return { x: middleX - width / 2, width, middle: middleX };
    });
    const lanes = columns.map((c, i) => c.lanes.map((lane, j) => ({
      ...lane, real: scene.lanes[i][j], r: sized(lane.usual, scene.lanes[i][j], "rise"),
    })));
    const sentR = columns.map((_, i) => sized(scene.sent.usual, scene.sent.real[i], "sift"));
    const poolR = sized(scene.pool.usual, scene.pool.real, "gather");

    columns.forEach((c, i) => lanes[i].forEach((lane) => funnel(
      ctx, { x0: bars[i].x, x1: bars[i].x + bars[i].width, y: layout.barY + 1 },
      { x: lane.x, half: lane.r * 0.72, y: lane.y }, geo(climb[lane.kind]), colourOf(c.key), colourOf(c.key), 0.3 * early * show(climb[lane.kind]))));
    columns.forEach((c, i) => lanes[i].forEach((lane) => funnel(
      ctx, { x0: lane.x - lane.r * 0.9, x1: lane.x + lane.r * 0.9, y: lane.y },
      { x: c.sift, half: sentR[i] * 0.75, y: layout.siftY }, geo(sift), colourOf(c.key), colourOf(c.key), 0.27 * early * show(sift))));
    // Each leaves in its own colour and arrives gold.
    columns.forEach((c, i) => funnel(
      ctx, { x0: c.sift - sentR[i] * 0.9, x1: c.sift + sentR[i] * 0.9, y: layout.siftY },
      { x: center, half: poolR * 0.5, y: layout.gold.pool }, geo(gather), colourOf(c.key), GOLD, 0.34 * middle * show(gather)));

    columns.forEach((c, i) => {
      const { x, width } = bars[i];
      ctx.fillStyle = rgba(colourOf(c.key), smooth(time / 0.5) * (0.92 - 0.3 * gather));
      ctx.beginPath();
      ctx.roundRect(x, layout.barY, Math.max(1, width), layout.barHeight, Math.min(layout.barHeight, width) / 2 * lerp(1, 0.5, open));
      ctx.fill();
    });
    thread(ctx, scene, { path: geo(at("named")), shown: show(at("named")), join: geo(gather), joinShown: show(gather), land: land(at("named")), r: sized(scene.joined.usual, scene.joined.real, "gather"), early });
    columns.forEach((c, i) => lanes[i].forEach((lane) =>
      bubble(ctx, lane.x, lane.y, lane.r * land(climb[lane.kind]), colourOf(c.key), 0.86 * early, ink.ground, show(climb[lane.kind]))));
    columns.forEach((c, i) =>
      bubble(ctx, c.sift, layout.siftY, sentR[i] * land(sift), colourOf(c.key), 0.9 * middle, ink.ground, show(sift)));

    if (look.words) {
      const write = writer(ctx, ink);
      columns.forEach((c, i) => {
        if (!layout.wide) return; // on a phone the pills below name the colours
        const label = getCollectionMeta(c.key)?.label ?? c.key;
        ctx.font = `500 11.5px ${ink.font}`;
        const name = [label, SHORT[c.key] ?? label].find((text) => ctx.measureText(text).width <= c.bar.width + 1);
        if (name) write(name, bars[i].middle, layout.barY + layout.barHeight + 10, 11.5, ink.muted, smooth((open - 0.6) / 0.4));
        });
      // A number appears once it is exact.
      const inside = (count: number | null, x: number, y: number, r: number, alpha: number) => {
        if (count && r >= 5) write(String(count), x, y + 0.5, Math.max(7.5, Math.min(15, r * 0.95 - 1)), gather < 0.5 ? ink.onColour : ink.text, alpha, "center", 600);
      };
      columns.forEach((c, i) => {
        lanes[i].forEach((lane) => inside(lane.real, lane.x, lane.y, lane.r, exact(plan, "rise", time) * (1 - 0.35 * gather)));
        inside(scene.sent.real[i], c.sift, layout.siftY, sentR[i], exact(plan, "sift", time) * (1 - 0.25 * gather));
      });
    }
  }

  const ctx = top;
  ctx.clearRect(0, 0, size.width, size.height);
  const y = layout.gold;
  // A slow glow on the newest gold while the next step is still running.
  const glow = (waiting: number) => 0.2 + (still ? 0 : 0.16 * waiting * (0.5 - 0.5 * Math.cos(now * 1.6)));
  const poolR = sized(scene.pool.usual, scene.pool.real, "gather");
  const keptR = sized(scene.kept.usual, scene.kept.real, "weigh");
  const shownR = sized(scene.shown.usual, scene.shown.real, "pick");
  funnel(ctx, { x0: center - poolR * 0.96, x1: center + poolR * 0.96, y: y.pool },
    { x: center, half: keptR * 0.86, y: y.kept }, geo(weigh), GOLD, GOLD, 0.45 * show(weigh));
  funnel(ctx, { x0: center - keptR * 0.96, x1: center + keptR * 0.96, y: y.kept },
    { x: center, half: shownR * 0.8, y: y.shown }, geo(pick), GOLD, LIGHT_GOLD, 0.55 * show(pick));
  gold(ctx, center, y.pool, poolR * Math.sqrt(land(gather)), 1 - 0.3 * landing(weigh), glow(smooth((gather - 0.8) / 0.2) * (1 - landing(weigh))), ink.ground, show(gather));
  gold(ctx, center, y.kept, keptR * land(weigh), 1 - 0.2 * landing(pick), glow(landing(weigh) * (1 - landing(pick))), ink.ground, show(weigh));
  // Nothing more is set aside, so the last funnel keeps its width all the way to the top.
  if (line > 0) {
    const front = lerp(y.shown, 0, geo(line));
    const beam = ctx.createLinearGradient(0, y.shown, 0, front);
    beam.addColorStop(0, rgba(LIGHT_GOLD, 0.55 * show(line)));
    beam.addColorStop(0.7, rgba(LIGHT_GOLD, 0.55 * show(line)));
    beam.addColorStop(1, rgba(LIGHT_GOLD, 0.55 * show(line) * smooth((line - 0.7) / 0.3)));
    ctx.fillStyle = beam;
    ctx.fillRect(center - shownR * 0.8, front, shownR * 1.6, y.shown - front);
  }
  gold(ctx, center, y.shown, shownR * land(pick), 1, 0.4, ink.ground, show(pick), 0.25);

  if (look.words) {
    const write = writer(ctx, ink);
    const inside = (count: number | null, atY: number, r: number, stage: StageName, past: number) => {
      if (count !== null) write(String(count), center, atY + 0.5, Math.max(8.5, Math.min(26, r * 0.8)), ink.onColour, exact(plan, stage, time) * (1 - 0.15 * past), "center", 600);
    };
    inside(scene.pool.real, y.pool, poolR, "gather", landing(weigh));
    inside(scene.kept.real, y.kept, keptR, "weigh", landing(pick));
    inside(scene.shown.real, y.shown, shownR, "pick", 0);
  }
  return atRest;
}

/** A number fades in as its bubble lands, and never before its count is known. */
const exact = (plan: Plan, name: StageName, time: number) =>
  plan.stages[name]?.arrived == null ? 0 : smooth((progress(plan, name, time) - 0.95) / 0.05);

/** The passages the AI named from memory: up the side while the library is searched, past
 *  Cohere, and into the gold with the rest. */
function thread(ctx: Ctx, scene: Scene, at: { path: number; shown: number; join: number; joinShown: number; land: number; r: number; early: number }) {
  if (at.path <= 0) return;
  const { layout, joined } = scene;
  // When every one it named had already been found, none is new, and the thread fades out.
  const none = joined.real === 0 ? 1 - smooth(at.join * 1.6) : 1;
  if (none <= 0) return;
  const spot = layout.named;
  const foot = { x: Math.min(layout.columns[0].bar.x + 5, spot.x), y: layout.barY };
  const goal = { x: layout.center, y: layout.gold.pool };
  type Dot = { x: number; y: number };
  const curve = (a: Dot, b: Dot, c: Dot, d: Dot, t: number): Dot => {
    const u = 1 - t;
    const of = (k: "x" | "y") => u ** 3 * a[k] + 3 * u * u * t * b[k] + 3 * u * t * t * c[k] + t ** 3 * d[k];
    return { x: of("x"), y: of("y") };
  };
  const draw = (a: Dot, b: Dot, c: Dot, d: Dot, upTo: number, width: number, alpha: number) => {
    ctx.strokeStyle = rgba(GOLD, alpha * none);
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    for (let i = 1; i <= 28; i++) {
      const q = curve(a, b, c, d, (i / 28) * upTo);
      ctx.lineTo(q.x, q.y);
    }
    ctx.stroke();
  };
  const width = Math.max(1.6, Math.min(4, at.r * 0.4));
  draw(foot, { x: foot.x, y: lerp(foot.y, spot.y, 0.85) }, { x: spot.x, y: lerp(foot.y, spot.y, 0.7) }, spot, at.path, width, 0.7 * at.early * at.shown);
  const on = [spot, { x: spot.x, y: lerp(spot.y, goal.y, 0.75) }, { x: lerp(spot.x, goal.x, 0.35), y: goal.y }, goal] as const;
  if (at.join > 0 && joined.real !== 0) draw(...on, at.join, width, 0.7 * at.early * at.joinShown);
  ctx.globalAlpha = none * at.shown * at.early;
  disc(ctx, spot.x, spot.y, Math.max(2, at.r) * at.land, rgba(GOLD, 1));
  ctx.globalAlpha = 1;
}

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
