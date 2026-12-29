import { FALLBACK_HEX, getCollectionMeta, hexToRgb } from "@/lib/collections";
import type { LaneKind } from "@/lib/search-progress";
import { countsInPlace, estimateFor } from "./estimate";
import { sampleKey, type Arrived } from "./events";
import { LATE, beam, flowOf, lerp, mix, rgba, specks, type Goal, type Mouth, type Rgb } from "./funnels";
import { layoutFor, radius, threadAt, type Layout, type LayoutOptions, type Size } from "./layout";
import { progress, settled, smooth, type Plan, type StageName } from "./schedule";

export interface JourneyLook {
  readonly widths: LayoutOptions["widths"];
  /** The numbers and the collection names. */
  readonly words: boolean;
  readonly logo: boolean;
  /** What belongs to a collection: tinted and outlined like its result cards, or solid. */
  readonly collections: "cards" | "solid";
}
export interface Ink { readonly text: string; readonly muted: string; readonly ground: string; /** For numbers on a coloured bubble. */ readonly onColour: string; readonly light: boolean; readonly font: string; /** Once it has loaded. */ readonly logo: CanvasImageSource | null }

const parse = (hex: string) => hexToRgb(hex).split(",").map(Number) as unknown as Rgb;
const GOLD = parse(FALLBACK_HEX);
const LIGHT_GOLD: Rgb = [232, 196, 104];
const colours = new Map<string, Rgb>();
function colourOf(key: string): Rgb {
  let rgb = colours.get(key);
  if (!rgb) colours.set(key, rgb = parse(getCollectionMeta(key)?.hex ?? FALLBACK_HEX));
  return rgb;
}
/** What each of a collection's searches moves by: they run question, sample passages, keyword. */
const stageOf = (key: string, kind: LaneKind, place: number): StageName =>
  kind === "question" ? "quick" : kind === "keyword" ? "keyword" : `rise:${sampleKey(key, place - 1)}`;
/** A bubble fills as its funnel reaches it. */
const landing = (p: number) => smooth((p - 0.86) / 0.14);
const DOT = 1.8;
/** The drawing within the 256 px logo file, without the margin around it. */
const LOGO = { x: 46, y: 15, width: 163, height: 232 };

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
  const layout = seen.started ? layoutFor(size, reserved, seen.started.collections, look, seen.planned?.samples) : null;
  if (!layout) return null;
  const { columns } = layout;
  const usual = estimateFor(columns.length);
  return {
    seen, look, layout,
    lanes: columns.map(({ key, lanes }) => {
      const found = seen.found?.collections[key];
      return found ? countsInPlace(lanes, found) : lanes.map(() => null);
    }),
    sent: { usual: usual.sent, real: columns.map(({ key }) => (seen.scored ? seen.scored.sent[key] ?? 0 : null)) },
    joined: { usual: usual.joined, real: seen.pooled?.joined ?? null },
    pool: { usual: usual.pool, real: seen.pooled?.total ?? null },
    kept: { usual: usual.kept, real: seen.rated?.kept ?? null },
    shown: { usual: usual.shown, real: seen.results?.count ?? null },
  };
}

type Ctx = CanvasRenderingContext2D;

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

/** A result card's tint and border (`cardShellStyle` in ChunkCard). */
const CARD = { fill: 0.32, border: 0.7 };

/** A collection's bubble, looking like its cards. It starts as a solid dot, too small to outline. */
function cardBubble(ctx: Ctx, x: number, y: number, r: number, colour: Rgb, alpha: number, ground: string, appear: number) {
  const opened = smooth((r - 2.5) / 3.5);
  bubble(ctx, x, y, r, colour, alpha * lerp(0.9, CARD.fill, opened), ground, appear);
  if (opened <= 0) return;
  ctx.globalAlpha = appear;
  ctx.strokeStyle = rgba(colour, alpha * CARD.border * opened);
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.arc(x, y, r - 0.5, 0, Math.PI * 2);
  ctx.stroke();
  ctx.globalAlpha = 1;
}

function gold(ctx: Ctx, x: number, y: number, r: number, alpha: number, ground: string, appear: number, bright = 0) {
  if (r <= 0.2 || appear <= 0) return;
  ctx.globalAlpha = appear;
  disc(ctx, x, y, r, ground);
  const fill = ctx.createRadialGradient(x - r * 0.25, y - r * 0.35, r * 0.05, x, y, r);
  fill.addColorStop(0, rgba(mix(LIGHT_GOLD, [255, 255, 255], bright), alpha));
  fill.addColorStop(1, rgba(GOLD, alpha));
  disc(ctx, x, y, r, fill);
  ctx.globalAlpha = 1;
}

/** `time`: picture time. `now`: real seconds, for the slow swell of light in a funnel still waiting.
 *  `still`: reduced motion, where every shape is drawn in its place and only fades in.
 *
 *  `base` holds everything up to the gold, `top` the gold. The AI steps are the long waits,
 *  and through them `base` does not move, so it is painted only when it changes (or when
 *  `fresh`). Returns whether `base` is now at rest. */
export function draw(base: Ctx, top: Ctx, fresh: boolean, scene: Scene, plan: Plan, time: number, now: number, ink: Ink, still: boolean): boolean {
  const { look, layout, seen } = scene;
  const { size, unit, columns, center } = layout;
  const at = (name: StageName) => progress(plan, name, time);
  const geo = (p: number) => (still ? (p > 0 ? 1 : 0) : p);
  const show = (p: number) => (still ? p : 1);
  /** A bubble starts as a dot when its funnel sets off and is full size when the funnel arrives.
   *  The funnel's front is the same size all the way. */
  const grown = (full: number, p: number) => {
    if (still || p <= 0) return p > 0 ? full : 0;
    return lerp(Math.min(DOT, full), full, p ** 2.4) * Math.min(1, p / 0.04);
  };
  /** While a funnel's step runs long, its light slowly swells. */
  const swell = (name: StageName) => (still ? 1
    : 1 + 0.22 * Math.sin(now * 2.1) * smooth((at(name) - 0.5) / 0.3) * (1 - settled(plan, name, time)));
  /** A radius on its way from the usual size to the real one. */
  const sized = (usual: number, real: number | null, name: StageName) => {
    const target = radius(unit, real ?? usual);
    return lerp(radius(unit, usual), target, still ? 1 : settled(plan, name, time));
  };
  const open = at("open"), sift = at("sift"), gather = at("gather"), weigh = at("weigh"), pick = at("pick");
  // A beam's last specks land a little after its light does.
  const atRest = gather === 1 && (still || time > plan.stages.gather!.end! + LATE);
  /** The specks of one stage's beams, drawn over all of them and under the bubbles. */
  const flow = (ctx: Ctx, name: StageName, mouth: Mouth, goal: Goal, colour: Rgb, alpha: number, count: number, seed: number) => {
    const stage = plan.stages[name];
    if (still || !stage) return;
    specks(ctx, mouth, goal, at(name), colour, alpha, ink.light, {
      count: Math.max(6, Math.min(22, Math.round(count * 0.8))), seed, age: time - stage.start,
      ...flowOf((age) => progress(plan, name, stage.start + age), (stage.arrived ?? Infinity) - stage.start, (stage.end ?? Infinity) - stage.start,
        mouth.y > layout.barY ? 0 : Math.min(0.8, (mouth.x1 - mouth.x0) / 1.8 / Math.abs(mouth.y - goal.y))),
    });
  };

  if (fresh || !atRest) {
    const ctx = base;
    ctx.clearRect(0, 0, size.width, size.height);
    // What has done its work steps back.
    const cards = look.collections === "cards";
    // A tint is quiet already, so it steps back half as far.
    const collectionBubble = (x: number, y: number, r: number, colour: Rgb, dim: number, solid: number, appear: number) =>
      (cards ? cardBubble(ctx, x, y, r, colour, lerp(1, dim, 0.5), ink.ground, appear) : bubble(ctx, x, y, r, colour, solid * dim, ink.ground, appear));
    const early = 1 - 0.5 * gather;
    const middle = 1 - 0.35 * gather;

    const bars = columns.map((c) => {
      const width = lerp(layout.barHeight, c.bar.width, geo(open));
      const middleX = lerp(c.seed, c.bar.x + c.bar.width / 2, geo(open));
      return { x: middleX - width / 2, width, middle: middleX };
    });
    const lanes = columns.map((c, i) => c.lanes.map((lane, j) => ({
      ...lane, stage: stageOf(c.key, lane.kind, j), real: scene.lanes[i][j], r: sized(lane.usual, scene.lanes[i][j], "rise"),
    })));
    const sentR = columns.map((_, i) => sized(scene.sent.usual, scene.sent.real[i], "sift"));
    const poolR = sized(scene.pool.usual, scene.pool.real, "gather");

    const beams = columns.flatMap((c, i) => {
      const colour = colourOf(c.key);
      return [
        ...lanes[i].map((lane) => ({
          name: lane.stage, count: lane.usual, colour, to: colour, alpha: 0.3 * early,
          mouth: { x0: bars[i].x, x1: bars[i].x + bars[i].width, y: layout.barY + 1 },
          goal: { x: lane.x, y: lane.y, tip: grown(lane.r, at(lane.stage)) },
        })),
        ...lanes[i].map((lane) => ({
          name: "sift" as const, count: scene.sent.usual / lanes[i].length, colour, to: colour, alpha: 0.27 * early,
          mouth: { x0: lane.x - lane.r * 0.9, x1: lane.x + lane.r * 0.9, y: lane.y },
          goal: { x: c.sift, y: layout.siftY, tip: grown(sentR[i], sift) },
        })),
        // Each leaves in its own colour and arrives gold.
        {
          name: "gather" as const, count: scene.sent.usual, colour, to: GOLD, alpha: 0.34 * middle,
          mouth: { x0: c.sift - sentR[i] * 0.9, x1: c.sift + sentR[i] * 0.9, y: layout.siftY },
          goal: { x: center, y: layout.gold.pool, tip: grown(poolR, gather) },
        },
      ];
    });
    for (const b of beams) beam(ctx, b.mouth, b.goal, geo(at(b.name)), b.colour, b.to, b.alpha * show(at(b.name)) * swell(b.name), ink.light);
    beams.forEach((b, i) => flow(ctx, b.name, b.mouth, b.goal, b.colour, 0.9, b.count, i));

    columns.forEach((c, i) => {
      const { x, width } = bars[i];
      const there = smooth(time / 0.5);
      const shape = (inset: number) => {
        const corner = Math.min(layout.barHeight, width) / 2 * lerp(1, 0.5, open);
        ctx.beginPath();
        ctx.roundRect(x + inset, layout.barY + inset, Math.max(1, width - 2 * inset), layout.barHeight - 2 * inset, Math.max(0, corner - inset));
      };
      ctx.fillStyle = rgba(colourOf(c.key), there * (cards ? CARD.fill : 0.92 - 0.3 * gather));
      shape(0);
      ctx.fill();
      if (cards) {
        ctx.strokeStyle = rgba(colourOf(c.key), there * CARD.border * (1 - 0.3 * gather));
        ctx.lineWidth = 1;
        shape(0.5);
        ctx.stroke();
      }
    });
    const known = seen.pooled ? smooth((time - seen.pooled.at) / 0.8) : 0;
    const usualJoined = radius(unit, scene.joined.usual);
    const joinedR = lerp(usualJoined, radius(unit, scene.joined.real ?? scene.joined.usual), still && known > 0 ? 1 : known);
    thread(ctx, scene, { path: geo(at("named")), shown: show(at("named")), join: geo(gather), joinShown: show(gather), r: joinedR, dot: grown(joinedR, at("named")), early, middle, ground: ink.ground });
    if (look.words && scene.joined.real) {
      // How many it named that the searches had not already sent, so the counts add up.
      const { x, y } = layout.named;
      const fits = joinedR >= 5;
      const alpha = known * smooth((at("named") - 0.95) / 0.05) * (1 - 0.25 * gather);
      writer(ctx, ink)(String(scene.joined.real), fits ? x : x + joinedR + 4, y + 0.5, fits ? Math.max(8.5, Math.min(15, joinedR * 0.95)) : 10,
        fits ? (gather < 0.5 ? ink.onColour : ink.text) : ink.text, alpha, fits ? "center" : "left", 600);
    }
    columns.forEach((c, i) => lanes[i].forEach((lane) =>
      collectionBubble(lane.x, lane.y, grown(lane.r, at(lane.stage)), colourOf(c.key), early, 0.86, show(at(lane.stage)))));
    columns.forEach((c, i) =>
      collectionBubble(c.sift, layout.siftY, grown(sentR[i], sift), colourOf(c.key), middle, 0.9, show(sift)));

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
        if (count && r >= 5) write(String(count), x, y + 0.5, Math.max(7.5, Math.min(15, r * 0.95 - 1)), gather < 0.5 && !cards ? ink.onColour : ink.text, alpha, "center", 600);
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
  const poolR = sized(scene.pool.usual, scene.pool.real, "gather");
  const keptR = sized(scene.kept.usual, scene.kept.real, "weigh");
  const shownR = sized(scene.shown.usual, scene.shown.real, "pick");
  const last = [
    { name: "weigh", count: scene.pool.usual, to: GOLD, alpha: 0.45,
      mouth: { x0: center - poolR * 0.96, x1: center + poolR * 0.96, y: y.pool }, goal: { x: center, y: y.kept, tip: grown(keptR, weigh) } },
    { name: "pick", count: scene.kept.usual, to: LIGHT_GOLD, alpha: 0.5,
      mouth: { x0: center - keptR * 0.96, x1: center + keptR * 0.96, y: y.kept }, goal: { x: center, y: y.shown, tip: grown(shownR, pick) } },
    // Nothing more is set aside, so the last funnel keeps its width all the way to the top.
    { name: "line", count: scene.shown.usual, to: LIGHT_GOLD, alpha: 0.5,
      mouth: { x0: center - shownR * 0.8, x1: center + shownR * 0.8, y: y.shown }, goal: { x: center, y: layout.logo ? layout.logo.top + layout.logo.height - 3 : 0, tip: shownR * 0.8 } },
  ] as const;
  for (const b of last) beam(ctx, b.mouth, b.goal, geo(at(b.name)), b.name === "line" ? LIGHT_GOLD : GOLD, b.to, b.alpha * show(at(b.name)) * (b.name === "line" ? 1 : swell(b.name)), ink.light);
  last.forEach((b, i) => flow(ctx, b.name, b.mouth, b.goal, LIGHT_GOLD, 0.9, b.count, i));
  if (layout.logo && ink.logo) {
    // Faint from the start; the last beam lights it. Its own ground is the page's.
    const { top: logoTop, height } = layout.logo;
    const width = height * (LOGO.width / LOGO.height);
    ctx.globalAlpha = lerp(0.24 * smooth(time / 0.9), 1, smooth((at("line") - 0.8) / 0.2));
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(ink.logo, LOGO.x, LOGO.y, LOGO.width, LOGO.height, center - width / 2, logoTop, width, height);
    ctx.globalAlpha = 1;
  }
  gold(ctx, center, y.pool, grown(poolR, gather), 1 - 0.3 * landing(weigh), ink.ground, show(gather));
  gold(ctx, center, y.kept, grown(keptR, weigh), 1 - 0.2 * landing(pick), ink.ground, show(weigh));
  gold(ctx, center, y.shown, grown(shownR, pick), 1, ink.ground, show(pick), 0.25);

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
function thread(ctx: Ctx, scene: Scene, at: { path: number; shown: number; join: number; joinShown: number; r: number; dot: number; early: number; middle: number; ground: string }) {
  if (at.path <= 0) return;
  const { layout, joined } = scene;
  // When every one it named had already been found, none is new, and the thread fades out.
  const none = joined.real === 0 ? 1 - smooth(at.join * 1.6) : 1;
  if (none <= 0) return;
  const spot = layout.named;
  const { foot } = spot;
  const goal = { x: layout.center, y: layout.gold.pool };
  type Dot = { x: number; y: number };
  const curve = (a: Dot, b: Dot, c: Dot, d: Dot, t: number): Dot => {
    const u = 1 - t;
    const of = (k: "x" | "y") => u ** 3 * a[k] + 3 * u * u * t * b[k] + 3 * u * t * t * c[k] + t ** 3 * d[k];
    return { x: of("x"), y: of("y") };
  };
  const draw = (way: (t: number) => Dot, upTo: number, width: number, alpha: number) => {
    ctx.strokeStyle = rgba(GOLD, alpha * none);
    ctx.lineWidth = width;
    ctx.beginPath();
    for (let i = 0; i <= 28; i++) {
      const { x, y } = way((i / 28) * upTo);
      if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
    }
    ctx.stroke();
  };
  const width = Math.max(1.6, Math.min(4, at.r * 0.4));
  draw((t) => threadAt(spot, t), at.path, width, 0.7 * at.early * at.shown);
  const on = [spot, { x: spot.x, y: lerp(spot.y, goal.y, 0.75) }, { x: lerp(spot.x, goal.x, 0.35), y: goal.y }, goal] as const;
  if (at.join > 0 && joined.real !== 0) draw((t) => curve(...on, t), at.join, width, 0.7 * at.early * at.joinShown);
  // As solid as the row of bubbles it stands in.
  bubble(ctx, foot.x, foot.y, 3, GOLD, 0.9 * at.early, at.ground, none * at.shown);
  bubble(ctx, spot.x, spot.y, at.dot, GOLD, 0.9 * at.middle, at.ground, none * at.shown);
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
