/**
 * The ways a funnel can be drawn. Each is a shape (how it narrows on the way up) and a paint.
 * `STYLES` is the list being compared; the one chosen will be the only one kept.
 */
export type Rgb = readonly [number, number, number];
type Ctx = CanvasRenderingContext2D;

export const rgba = (c: Rgb, alpha: number) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${alpha.toFixed(3)})`;
export const lerp = (a: number, b: number, p: number) => a + (b - a) * p;
export const mix = (a: Rgb, b: Rgb, p: number): Rgb => [lerp(a[0], b[0], p), lerp(a[1], b[1], p), lerp(a[2], b[2], p)];

type Shape = "sweep" | "beam" | "straight";
type Paint = "glow" | "threads" | "glass" | "beam";

export const STYLES = [
  { key: "soft", name: "Soft light", note: "The one you chose.", shape: "sweep", paint: "glow" },
  { key: "threads", name: "Threads", note: "Fine strands drawn together, like cloth gathered into a knot.", shape: "sweep", paint: "threads" },
  { key: "glass", name: "Glass", note: "Clear, with only the edges drawn.", shape: "sweep", paint: "glass" },
  { key: "beams", name: "Window light", note: "Straight beams, like sun through stained glass. Colours mix where they cross.", shape: "beam", paint: "beam" },
] as const satisfies readonly { key: string; name: string; note: string; shape: Shape; paint: Paint }[];
export type FunnelStyle = (typeof STYLES)[number]["key"];

export const styleOf = (key: FunnelStyle): { shape: Shape; paint: Paint } => STYLES.find((s) => s.key === key) ?? STYLES[0];

const STEPS = 28;
const heights = Array.from({ length: STEPS + 1 }, (_, i) => i / STEPS);

/** The sweep's S-curve: how far across it is at each height. */
const SWEEP = heights.map((height) => {
  let low = 0, high = 1;
  for (let n = 0; n < 22; n++) {
    const t = (low + high) / 2, u = 1 - t;
    if (3 * u * u * t * 0.42 + 3 * u * t * t * 0.5 + t ** 3 < height) low = t; else high = t;
  }
  return 3 * (1 - high) * high * high + high ** 3;
});
export const sweep = (h: number) => {
  const at = Math.min(STEPS - 1e-6, h * STEPS);
  return lerp(SWEEP[at | 0], SWEEP[(at | 0) + 1], at % 1);
};

export interface FunnelLook { readonly shape: Shape; readonly paint: Paint; readonly light: boolean }

/** A funnel growing out of a wide mouth toward a bubble, its front `height` (0 to 1) of the way
 *  there. The front is rounded and `tip` in radius: the size the bubble has at that moment, so
 *  the two grow together and meet as one circle. The whole funnel is reshaped as it climbs,
 *  always narrowing from its mouth to its front, so it is never a finished shape uncovered. */
export function funnel(
  ctx: Ctx, mouth: { x0: number; x1: number; y: number }, goal: { x: number; y: number; tip: number },
  height: number, low: Rgb, high: Rgb, alpha: number, look: FunnelLook,
) {
  if (height <= 0.002 || alpha <= 0.004) return;
  const { tip } = goal;
  const middle = (mouth.x0 + mouth.x1) / 2;
  const mouthHalf = (mouth.x1 - mouth.x0) / 2;
  const curved = look.shape === "sweep";
  // The front travels one path, so funnels from one mouth climb together and part near the top.
  const path = (h: number) => ({ x: lerp(middle, goal.x, curved ? sweep(h) : h), y: lerp(mouth.y, goal.y, h) });
  const rows = heights.map((h) => {
    const at = path(h * height);
    const a = path(Math.max(0, h * height - 0.02)), b = path(Math.min(1, h * height + 0.02));
    // Level at the mouth, square to its path at the front, so a slanting funnel is not pinched.
    const narrowed = curved ? sweep(h) : h;
    const tilt = Math.atan2(b.x - a.x, a.y - b.y);
    return { ...at, tilt, dx: lerp(mouthHalf, tip * Math.cos(tilt), narrowed), dy: tip * Math.sin(tilt) * narrowed };
  });
  const front = rows[STEPS];

  const paint = (strength: (h: number) => number) => {
    const fill = ctx.createLinearGradient(0, mouth.y, 0, front.y - tip);
    for (let i = 0; i <= 4; i++) {
      const h = (i / 4) * height;
      fill.addColorStop(i / 4, rgba(mix(low, high, h), Math.min(1, strength(h))));
    }
    return fill;
  };
  const side = (f: number) => rows.forEach((row, i) => {
    if (i) ctx.lineTo(row.x + f * row.dx, row.y + f * row.dy); else ctx.moveTo(row.x + f * row.dx, row.y + f * row.dy);
  });
  const outline = () => {
    ctx.beginPath();
    side(-1);
    ctx.arc(front.x, front.y, tip, Math.PI + front.tilt, front.tilt);
    for (let i = STEPS; i >= 0; i--) ctx.lineTo(rows[i].x + rows[i].dx, rows[i].y + rows[i].dy);
  };

  switch (look.paint) {
    case "threads": {
      const count = Math.max(5, Math.min(26, Math.round(mouthHalf / 4)));
      ctx.strokeStyle = paint((h) => alpha * (1.1 + 0.9 * h));
      ctx.lineWidth = 0.9;
      ctx.beginPath();
      for (let n = 0; n < count; n++) {
        const f = (n / (count - 1)) * 2 - 1;
        const cap = tip * Math.sqrt(1 - f * f);
        side(f);
        ctx.lineTo(front.x + f * front.dx + cap * Math.sin(front.tilt), front.y + f * front.dy - cap * Math.cos(front.tilt));
      }
      ctx.stroke();
      return;
    }
    case "glass": {
      outline();
      ctx.fillStyle = paint(() => alpha * 0.22);
      ctx.fill();
      ctx.strokeStyle = paint((h) => alpha * (1.3 + 1.3 * h));
      ctx.lineWidth = 1.2;
      ctx.stroke();
      return;
    }
    case "beam": {
      outline();
      const before = ctx.globalCompositeOperation;
      ctx.globalCompositeOperation = look.light ? "multiply" : "lighter";
      ctx.fillStyle = paint((h) => alpha * (0.6 - 0.1 * h));
      ctx.fill();
      ctx.globalCompositeOperation = before;
      return;
    }
    default:
      outline();
      ctx.fillStyle = paint((h) => alpha * (0.3 + 0.7 * h));
      ctx.fill();
  }
}
