import type { Arrived, LaneKind } from "./events";

/** Where everything goes. Pure: the same size and the same steps give the same picture. */
export interface Size { readonly width: number; readonly height: number }
export interface LayoutOptions {
  /** Library widths: `gentle` (a least width for each, the rest shared by size) or `true`. */
  readonly widths: "gentle" | "true";
  readonly labels: boolean;
}
export interface Lane { readonly kind: LaneKind; readonly x: number; readonly y: number; readonly count: number }
export interface Column {
  readonly key: string;
  readonly words: number;
  /** The collection's part of the library bar. */
  readonly bar: { readonly x: number; readonly width: number };
  readonly seed: number;
  /** The searches as first known, after the sample passages are written, and once counted. */
  readonly lanes: { readonly before: Lane[]; readonly split: Lane[]; readonly counted: Lane[] };
  readonly sift: number;
}
export interface Layout {
  readonly size: Size;
  /** One passage covers a circle of this radius, in every bubble. */
  readonly unit: number;
  readonly barY: number;
  readonly barHeight: number;
  readonly columns: readonly Column[];
  readonly siftY: number;
  readonly center: number;
  readonly gold: { readonly pool: number; readonly kept: number; readonly shown: number };
  readonly named: { readonly x: number; readonly y: number };
}

export const SEED = 2.4; // radius of a search that has come back but is not yet counted
const CAPTION = 50;
const BAR_LABEL = 17;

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
  const floor = widths === "true" ? 0 : Math.min(least, (room * 0.62) / words.length);
  const all = words.reduce((a, b) => a + b, 0);
  return words.map((w) => floor + (w / all) * (room - floor * words.length));
}

interface Packed { width: number; height: number; clusters: { width: number; lanes: { x: number; y: number }[] }[] }

/** Each collection's bubbles side by side, over `rows` staggered rows so they nest. */
function pack(groups: number[][], unit: number, rows: number, between: number): Packed {
  const biggest = Math.max(SEED, ...groups.flat().map((n) => radius(unit, n)));
  const step = biggest * (rows === 2 ? 1.5 : 1.75);
  const clusters = groups.map((counts) => {
    const placed: { x: number; y: number; r: number }[] = [];
    counts.forEach((count, i) => {
      const r = Math.max(SEED, radius(unit, count));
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

/** Bubble centres for one state of the searches row, spread over the full width. */
function place(packed: Packed, left: number, room: number, middleY: number, counts: number[][], kinds: LaneKind[][]): Lane[][] {
  const spare = Math.max(0, room - packed.width);
  const groups = packed.clusters.length;
  const extra = groups > 1 ? Math.min(spare / groups, 46) : 0;
  let x = left + (room - (packed.width + extra * (groups - 1))) / 2;
  const between = groups > 1
    ? (packed.width - packed.clusters.reduce((t, c) => t + c.width, 0)) / (groups - 1) : 0;
  return packed.clusters.map((cluster, g) => {
    const ys = cluster.lanes.map((l) => l.y);
    const middle = (Math.min(...ys) + Math.max(...ys)) / 2;
    const lanes = cluster.lanes.map((lane, i) => ({
      kind: kinds[g][i], count: counts[g][i], x: x + lane.x, y: middleY + lane.y - middle,
    }));
    x += cluster.width + between + extra;
    return lanes;
  });
}

export function layoutFor(
  size: Size, reserved: Size | null, seen: Arrived, options: LayoutOptions,
): Layout | null {
  if (!seen.started || size.width < 80 || size.height < 120) return null;
  const { width, height } = size;
  const columns = centreOut(seen.started.collections);
  const n = columns.length;
  const wide = width >= 700;
  const center = width / 2;

  // The question sits top right. Where it would reach the gold column, start below it.
  const covers = reserved && width - 32 - reserved.width < center + 130;
  const top = covers ? 16 + reserved.height + 14 : 26;
  const barHeight = Math.round(Math.min(24, Math.max(13, height * 0.032)));
  const barY = height - (options.labels ? CAPTION + BAR_LABEL : 14) - barHeight;
  const across = barY - top;

  const margin = wide ? 40 : 14;
  const barRoom = Math.min(width - margin * 2, n === 1 ? 560 : n <= 4 ? 860 : 1280);
  const gap = wide ? 3 : 2;
  const widths = barWidths(columns.map((c) => c.words), barRoom, gap, options.widths, wide ? 56 : 15);

  // How many passages later steps can hold is known before they run, so the picture is laid
  // out once and does not shift: each collection sends 10 to 25 and at most 20 are shown.
  const seats = Math.min(25, Math.max(10, Math.floor(80 / n)));
  const pool = seats * n + 5;

  const known = columns.map(({ key }) => seen.found?.collections[key]?.lanes ?? null);
  const answers = columns.map(({ key }) => seen.imagined?.answers[key] ?? 0);
  const kinds = answers.map((count): LaneKind[] => ["question", ...Array<LaneKind>(count).fill("imagined"), "keyword"]);
  const counts = known.map((lanes, i) => lanes?.map((l) => l.count) ?? kinds[i].map(() => 20));

  // The largest scale at which every row fits, across and down.
  const laneRoom = Math.min(barRoom, n === 1 ? 460 : 1180) - (wide ? 60 : 24);
  const between = wide ? 16 : 5;
  const minGap = Math.max(across < 260 ? 6 : 10, across * 0.05);
  const later = 2 * (Math.sqrt(seats) + 2 * Math.sqrt(pool) + Math.sqrt(20));
  let unit = 0.6;
  let rows = 1;
  for (const r of [1, 2, 3]) {
    let low = 0.4;
    let high = 7.5;
    for (let i = 0; i < 18; i++) {
      const mid = (low + high) / 2;
      const packed = pack(counts, mid, r, between);
      const fits = packed.width <= laneRoom && packed.height + later * mid + minGap * 6.4 <= across;
      if (fits) low = mid; else high = mid;
    }
    if (low > unit * 1.08) { unit = low; rows = r; }
  }

  const packed = pack(counts, unit, rows, between);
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

  const laneLeft = center - laneRoom / 2 + (wide ? 0 : 10);
  const counted = place(packed, laneLeft, laneRoom, laneY, counts, kinds);
  const even = kinds.map((k) => k.map(() => 12));
  const splitLanes = place(pack(even, unit, rows, between), laneLeft, laneRoom, laneY, even, kinds);
  const two = kinds.map((): LaneKind[] => ["question", "keyword"]);
  const twoCounts = two.map((k) => k.map(() => 12));
  const before = place(pack(twoCounts, unit, rows, between), laneLeft, laneRoom, laneY, twoCounts, two);

  const siftPitch = n === 1 ? 0
    : Math.max(2 * siftR + 5, Math.min((laneRoom * (n <= 4 ? 0.42 : 0.6)) / (n - 1), 2 * siftR + 70));
  const siftLeft = center - (siftPitch * (n - 1)) / 2;

  let barX = center - barRoom / 2;
  return {
    size, unit, barY, barHeight, center, siftY,
    gold: { pool: poolY, kept: keptY, shown: shownY },
    named: { x: Math.max(12, siftLeft - siftR - Math.max(26, laneRoom * 0.09)), y: siftY },
    columns: columns.map((column, i) => {
      const bar = { x: barX, width: widths[i] };
      barX += widths[i] + gap;
      return {
        ...column, bar, seed: center - barRoom / 2 + ((i + 0.5) / n) * barRoom,
        lanes: { before: before[i], split: splitLanes[i], counted: counted[i] },
        sift: siftLeft + siftPitch * i,
      };
    }),
  };
}
