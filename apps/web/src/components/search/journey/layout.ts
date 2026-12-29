import type { Counts } from "@/lib/search-progress";
import { estimateFor, expectedLanes, wordsIn, type ExpectedLane } from "./estimate";
import { lerp, sweep } from "./funnels";

/**
 * Where everything goes. Decided once, from what is known when a search starts, so nothing
 * changes place while it runs: a later count only changes a bubble's size.
 */
export interface Size { readonly width: number; readonly height: number }
export interface LayoutOptions {
  /** Library widths: `gentle` (a least width for each, the rest shared by size) or `true`. */
  readonly widths: "gentle" | "true";
  readonly words: boolean;
  /** The logo at the top, for the last beam to light. */
  readonly logo: boolean;
}
export interface Lane extends ExpectedLane { readonly x: number; readonly y: number }
export interface Column {
  readonly key: string;
  readonly words: number;
  /** The collection's part of the library bar. */
  readonly bar: { readonly x: number; readonly width: number };
  readonly seed: number;
  /** Its searches. */
  readonly lanes: readonly Lane[];
  /** Where its best passages gather. */
  readonly sift: number;
}
export interface Layout {
  readonly size: Size;
  readonly wide: boolean;
  /** One passage covers a circle of this radius, in every bubble. */
  readonly unit: number;
  readonly barY: number;
  readonly barHeight: number;
  readonly columns: readonly Column[];
  readonly siftY: number;
  readonly center: number;
  /** Left out where there is no room for it. */
  readonly logo: { readonly top: number; readonly height: number } | null;
  readonly gold: { readonly pool: number; readonly kept: number; readonly shown: number };
  /** Where the passages named from memory gather, and the foot of the thread leading there. */
  readonly named: { readonly x: number; readonly y: number; readonly foot: { readonly x: number; readonly y: number } };
}

const BAR_LABEL = 17;

/** The gold thread's way up: it bends in over the collections, as their own funnels do. */
export const threadAt = ({ x, y, foot }: Layout["named"], t: number) => ({ x: lerp(foot.x, x, sweep(t) ** 2), y: lerp(foot.y, y, t) });

export const radius = (unit: number, count: number) => unit * Math.sqrt(count);

/** The largest collection in the middle, so the bar and its funnels lean inward. */
function centreOut<T extends { words: number }>(items: readonly T[]): T[] {
  const ordered: T[] = [];
  [...items].sort((a, b) => b.words - a.words)
    .forEach((item, i) => (i % 2 ? ordered.unshift(item) : ordered.push(item)));
  return ordered;
}

function barWidths(words: number[], total: number, gap: number, widths: LayoutOptions["widths"], least: number) {
  const room = total - gap * (words.length - 1);
  const floor = widths === "true" ? 0 : Math.min(least, (room * 0.72) / words.length);
  const all = words.reduce((a, b) => a + b, 0);
  return words.map((w) => floor + (w / all) * (room - floor * words.length));
}

interface Packed { width: number; height: number; clusters: { width: number; lanes: { x: number; y: number }[] }[] }

/** Each collection's bubbles side by side, over `rows` staggered rows so they nest. */
function pack(groups: number[][], unit: number, rows: number, between: number): Packed {
  const biggest = Math.max(1, ...groups.flat().map((n) => radius(unit, n)));
  const step = biggest * (rows === 2 ? 1.5 : 1.75);
  const clusters = groups.map((counts) => {
    const placed: { x: number; y: number; r: number }[] = [];
    counts.forEach((count, i) => {
      const r = radius(unit, count);
      const y = (i % rows) * step;
      let x = i === 0 ? r : 0;
      for (const other of placed) {
        const reach = r + other.r + 2.5;
        const dy = Math.abs(y - other.y);
        if (dy < reach) x = Math.max(x, other.x + Math.sqrt(reach * reach - dy * dy));
        x = Math.max(x, other.x + 3);
      }
      placed.push({ x: Math.max(x, r), y, r });
    });
    const width = Math.max(...placed.map((p) => p.x + p.r));
    return { width, lanes: placed.map(({ x, y }) => ({ x, y })) };
  });
  const width = clusters.reduce((total, c) => total + c.width, 0) + between * (groups.length - 1);
  const used = Math.min(rows, Math.max(...groups.map((g) => g.length)));
  return { width, height: (used - 1) * step + 2 * biggest, clusters };
}

/** Bubble centres, spread over the full width. */
function place(packed: Packed, left: number, room: number, middleY: number): { x: number; y: number }[][] {
  const groups = packed.clusters.length;
  const own = packed.clusters.reduce((t, c) => t + c.width, 0);
  const extra = groups > 1 ? Math.min(Math.max(0, room - packed.width) / groups, 46) : 0;
  const between = groups > 1 ? (packed.width - own) / (groups - 1) + extra : 0;
  let x = left + (room - own - between * (groups - 1)) / 2;
  return packed.clusters.map((cluster) => {
    const ys = cluster.lanes.map((l) => l.y);
    const middle = (Math.min(...ys) + Math.max(...ys)) / 2;
    const lanes = cluster.lanes.map((lane) => ({ x: x + lane.x, y: middleY + lane.y - middle }));
    x += cluster.width + between;
    return lanes;
  });
}

export function layoutFor(
  size: Size, reserved: Size | null, collections: readonly string[], options: LayoutOptions, planned?: Counts,
): Layout | null {
  if (!collections.length || size.width < 80 || size.height < 120) return null;
  const { width, height } = size;
  const columns = centreOut(collections.map((key) => ({ key, words: wordsIn(key) })));
  const n = columns.length;
  const wide = width >= 700;
  const center = width / 2;

  // The question sits top right. Where it would reach the gold column, start below it.
  const covers = reserved && width - 32 - reserved.width < center + 90;
  const firstFree = covers ? 16 + reserved.height + 14 : 26;
  const barHeight = Math.round(Math.min(24, Math.max(13, height * 0.032)));
  const barY = height - (options.words && wide ? BAR_LABEL + 10 : 14) - barHeight;
  const logoHeight = Math.round(wide ? Math.min(120, Math.max(64, height * 0.14)) : Math.min(76, height * 0.12));
  const logo = options.logo && barY - firstFree - logoHeight > 280 ? { top: firstFree - 10, height: logoHeight } : null;
  const top = logo ? logo.top + logo.height + 14 : firstFree;
  const across = barY - top;

  // The passages named from memory climb their own channel, left of the library.
  const channel = wide ? 34 : 19;
  const margin = wide ? 40 : 10;
  const barRoom = Math.min(width - margin * 2 - channel, n === 1 ? 560 : n <= 4 ? 860 : 1280);
  const gap = wide ? 3 : 2;
  const widths = barWidths(columns.map((c) => c.words), barRoom, gap, options.widths, wide ? 58 : 15);

  // Each collection sends 10 to 25 and at most 20 are shown, whatever the search.
  const usual = estimateFor(n);
  const seats = Math.min(25, Math.max(10, Math.floor(80 / n)));
  const pool = seats * n + 5;
  const barLeft = Math.max(margin + channel, center - barRoom / 2);
  const barMiddle = barLeft + barRoom / 2;
  const lanes = columns.map(({ key }) => expectedLanes(key, n, planned));
  // The room each bubble is given. A laptop has space for the most a search ever found; on a
  // phone that would shrink every bubble, so it is a little over the usual.
  const slots = lanes.map((group) => group.map((lane) => (wide ? Math.max(lane.usual, lane.most * 0.94) : lane.usual * 1.1)));

  // The largest scale at which every row fits, across and down.
  const laneRoom = Math.min(barRoom, n === 1 ? 460 : 1180) - (wide ? 60 : 10);
  const between = wide ? 14 : 4;
  const minGap = Math.max(across < 260 ? 6 : 10, across * 0.05);
  const later = 2 * (Math.sqrt(seats) + Math.sqrt(pool) + Math.sqrt(Math.max(usual.kept, pool * 0.8)) + Math.sqrt(20));
  let unit = 0.6;
  let rows = 1;
  for (const r of [1, 2, 3]) {
    let low = 0.4;
    let high = 7.5;
    for (let i = 0; i < 18; i++) {
      const mid = (low + high) / 2;
      const packed = pack(slots, mid, r, between);
      const fits = packed.width <= laneRoom && packed.height + later * mid + minGap * 6.4 <= across;
      if (fits) low = mid; else high = mid;
    }
    if (low > unit * 1.08) { unit = low; rows = r; }
  }

  const packed = pack(slots, unit, rows, between);
  const siftR = radius(unit, seats);
  const poolR = radius(unit, pool);
  const shownR = radius(unit, 20);
  const free = Math.max(0, across - packed.height - 2 * (siftR + 2 * poolR + shownR));
  const share = free / 6.4;
  const laneY = barY - share * 1.4 - packed.height / 2;
  const siftY = laneY - packed.height / 2 - share * 1.1 - siftR;
  const poolY = siftY - siftR - share * 1.5 - poolR;
  const keptY = poolY - poolR * 2 - share * 0.8;
  const shownY = keptY - poolR - share * 0.8 - shownR;
  const placed = place(packed, barMiddle - laneRoom / 2, laneRoom, laneY);

  const siftPitch = n === 1 ? 0
    : Math.max(2 * siftR + 5, Math.min((laneRoom * (n <= 4 ? 0.42 : 0.6)) / (n - 1), 2 * siftR + 70));
  const siftLeft = center - (siftPitch * (n - 1)) / 2;

  // The thread bends in as far as it can while keeping clear of the first collection: its
  // bubbles at their largest, and its funnels.
  const foot = { x: barLeft - channel + (wide ? 8 : 5), y: barY + barHeight / 2 };
  const first = lanes[0].map((lane, j) => ({ ...placed[0][j], r: radius(unit, lane.most) }));
  const clear = (x: number) => Array.from({ length: 41 }, (_, i) => threadAt({ x, y: siftY, foot }, i / 40)).every((p) =>
    first.every((lane) => {
      if (Math.hypot(lane.x - p.x, lane.y - p.y) < lane.r + 6) return false;
      const [from, to, h] = p.y > lane.y
        ? [barLeft, lane.x - lane.r, (barY - p.y) / (barY - lane.y)]
        : [lane.x - lane.r, siftLeft - siftR, (lane.y - p.y) / (lane.y - siftY)];
      return h < 0 || lerp(from, to, sweep(h)) - p.x >= 6;
    }));
  const furthest = Math.min((foot.y - siftY) * 0.35, (siftLeft - siftR - foot.x) * 0.6);
  let bend = Math.max(0, furthest);
  while (bend > 0 && !clear(foot.x + bend)) bend = Math.max(0, bend - 2);

  let barX = barLeft;
  return {
    size, wide, unit, barY, barHeight, center, siftY, logo,
    gold: { pool: poolY, kept: keptY, shown: shownY },
    named: { x: foot.x + bend, y: siftY, foot },
    columns: columns.map((column, i) => {
      const bar = { x: barX, width: widths[i] };
      barX += widths[i] + gap;
      return {
        ...column, bar, seed: barLeft + ((i + 0.5) / n) * barRoom,
        lanes: lanes[i].map((lane, j) => ({ ...lane, ...placed[i][j] })), sift: siftLeft + siftPitch * i,
      };
    }),
  };
}
