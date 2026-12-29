/**
 * The ways a funnel can be drawn. Each is a shape (how it narrows on the way up) and a paint.
 * `STYLES` is the list being compared; the one chosen will be the only one kept.
 */
export type Rgb = readonly [number, number, number];
type Ctx = CanvasRenderingContext2D;

export const rgba = (c: Rgb, alpha: number) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${alpha.toFixed(3)})`;
export const lerp = (a: number, b: number, p: number) => a + (b - a) * p;
export const mix = (a: Rgb, b: Rgb, p: number): Rgb => [lerp(a[0], b[0], p), lerp(a[1], b[1], p), lerp(a[2], b[2], p)];
const ease = (p: number) => { const t = Math.min(1, Math.max(0, p)); return t * t * (3 - 2 * t); };

type Shape = "sweep" | "spout" | "liquid" | "beam" | "arch" | "straight";
type Paint = "glow" | "threads" | "glass" | "ribbon" | "liquid" | "beam" | "tide" | "ripples";

export const STYLES = [
  { key: "soft", name: "Soft light", note: "The one you have now.", shape: "sweep", paint: "glow" },
  { key: "dot", name: "Growing dot", note: "The same funnel. Each bubble starts as a dot and grows as the funnel nears it.", shape: "sweep", paint: "glow", grows: true },
  { key: "threads", name: "Threads", note: "Fine strands drawn together, like cloth gathered into a knot.", shape: "sweep", paint: "threads" },
  { key: "glass", name: "Glass", note: "Clear, with only the edges drawn.", shape: "sweep", paint: "glass" },
  { key: "ribbon", name: "Ribbon", note: "Flat, solid colour with no glow.", shape: "sweep", paint: "ribbon" },
  { key: "spout", name: "Spout", note: "A kitchen funnel: a wide cone, then a narrow neck.", shape: "spout", paint: "glow" },
  { key: "liquid", name: "Liquid", note: "Pulls thin in the middle, then swells into the bubble.", shape: "liquid", paint: "liquid" },
  { key: "beams", name: "Window light", note: "Straight beams, like sun through stained glass. Colours mix where they cross.", shape: "beam", paint: "beam" },
  { key: "tide", name: "Tide", note: "Slow waves of light roll up a funnel until it lands.", shape: "sweep", paint: "tide" },
  { key: "ripples", name: "Ripples", note: "Built from level lines, closer to a contour map.", shape: "sweep", paint: "ripples" },
  { key: "arch", name: "Gothic arch", note: "Stays wide, then closes to a point like a church window.", shape: "arch", paint: "glass" },
] as const satisfies readonly { key: string; name: string; note: string; shape: Shape; paint: Paint; grows?: boolean }[];
export type FunnelStyle = (typeof STYLES)[number]["key"];

export const styleOf = (key: FunnelStyle) => {
  const style = STYLES.find((s) => s.key === key) ?? STYLES[0];
  return { shape: style.shape as Shape, paint: style.paint as Paint, grows: "grows" in style };
};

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
const sweep = (h: number) => {
  const at = Math.min(STEPS - 1e-6, h * STEPS);
  return lerp(SWEEP[at | 0], SWEEP[(at | 0) + 1], at % 1);
};

/** At height `h`: how far the middle has moved across, and the half-width. */
function shapeAt(shape: Shape, h: number, mouth: number, neck: number): { across: number; half: number } {
  switch (shape) {
    case "straight": return { across: h, half: neck };
    case "beam": return { across: h, half: lerp(mouth, neck, h) };
    case "arch": {
      const closing = 1 - Math.sqrt(1 - h * h * 0.9999);
      return { across: h ** 2.2, half: lerp(mouth, neck * 0.5, closing) };
    }
    case "spout": return { across: sweep(h), half: lerp(mouth, Math.max(0.9, neck * 0.3), ease(h / 0.52)) };
    case "liquid": {
      const waist = Math.max(0.9, neck * 0.32);
      return { across: sweep(h), half: h < 0.62 ? lerp(mouth, waist, ease(h / 0.62)) : lerp(waist, neck * 1.2, ((h - 0.62) / 0.38) ** 2) };
    }
    default: return { across: sweep(h), half: lerp(mouth, neck, sweep(h)) };
  }
}

export interface FunnelLook {
  readonly shape: Shape; readonly paint: Paint;
  readonly ground: Rgb; readonly light: boolean;
  /** Real seconds, for `tide`; and how much of its movement is left. */
  readonly now: number; readonly moving: number;
}

/** A funnel from a wide mouth to a bubble, its front `height` (0 to 1) of the way up. Several
 *  from one mouth climb as one and part near the top. */
export function funnel(
  ctx: Ctx, mouth: { x0: number; x1: number; y: number }, neck: { x: number; half: number; y: number },
  height: number, low: Rgb, high: Rgb, alpha: number, look: FunnelLook,
) {
  if (height <= 0.002 || alpha <= 0.004) return;
  const middle = (mouth.x0 + mouth.x1) / 2;
  const mouthHalf = (mouth.x1 - mouth.x0) / 2;
  const rows: { x: number; half: number; y: number }[] = [];
  for (const h of heights) {
    const at = Math.min(h, height);
    const { across, half } = shapeAt(look.shape, at, mouthHalf, neck.half);
    rows.push({ x: lerp(middle, neck.x, across), half, y: lerp(mouth.y, neck.y, at) });
    if (h >= height) break;
  }
  const front = rows.at(-1)!.y;
  const landed = ease((height - 0.8) / 0.2);
  const fade = Math.min(0.5, 0.22 / height);

  /** Up the funnel, from the mouth to the front, which is light fading out until it lands. */
  const paint = (strength: (h: number) => number, colour: (h: number) => Rgb = (h) => mix(low, high, h)) => {
    const fill = ctx.createLinearGradient(0, mouth.y, 0, front);
    const stops = look.paint === "tide" ? 14 : 4;
    for (let i = 0; i <= stops; i++) {
      const t = (i / stops) * (1 - fade);
      fill.addColorStop(t, rgba(colour(t * height), Math.min(1, strength(t * height))));
    }
    fill.addColorStop(1, rgba(colour(height), Math.min(1, strength(height)) * landed));
    return fill;
  };
  const strand = (f: number) => rows.forEach((row, i) => {
    const x = row.x + (f * 2 - 1) * row.half;
    if (i) ctx.lineTo(x, row.y); else ctx.moveTo(x, row.y);
  });
  const outline = () => {
    ctx.beginPath();
    strand(0);
    for (let i = rows.length - 1; i >= 0; i--) ctx.lineTo(rows[i].x + rows[i].half, rows[i].y);
    ctx.closePath();
  };
  const rising = (h: number) => alpha * (0.3 + 0.7 * h);

  switch (look.paint) {
    case "threads": {
      const count = Math.max(5, Math.min(26, Math.round(mouthHalf / 4)));
      ctx.strokeStyle = paint((h) => alpha * (1.1 + 0.9 * h));
      ctx.lineWidth = 0.9;
      ctx.beginPath();
      for (let i = 0; i < count; i++) strand(count === 1 ? 0.5 : i / (count - 1));
      ctx.stroke();
      return;
    }
    case "glass": {
      outline();
      ctx.fillStyle = paint(() => alpha * 0.22);
      ctx.fill();
      ctx.strokeStyle = paint((h) => alpha * (1.3 + 1.3 * h));
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      strand(0);
      strand(1);
      ctx.stroke();
      return;
    }
    case "ribbon":
    case "liquid": {
      // Solid, so funnels from one mouth read as one shape until they part.
      const depth = look.paint === "liquid" ? (h: number) => 0.3 + 0.55 * h * h : () => 0.5;
      const strength = alpha * 3.2;
      outline();
      ctx.fillStyle = paint(() => 1, (h) => mix(look.ground, mix(low, high, h), Math.min(1, depth(h) * strength)));
      ctx.fill();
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
    case "ripples": {
      outline();
      ctx.fillStyle = paint(() => alpha * 0.18);
      ctx.fill();
      ctx.strokeStyle = paint((h) => alpha * (1.3 + 1.1 * h));
      ctx.lineWidth = 1;
      ctx.beginPath();
      const length = Math.abs(neck.y - mouth.y);
      const gap = length > 90 ? 7 : 5;
      for (let y = gap; y < length * height; y += gap) {
        const { across, half } = shapeAt(look.shape, y / length, mouthHalf, neck.half);
        const x = lerp(middle, neck.x, across);
        ctx.moveTo(x - half, mouth.y - y);
        ctx.quadraticCurveTo(x, mouth.y - y - Math.min(5, half * 0.25), x + half, mouth.y - y);
      }
      ctx.stroke();
      return;
    }
    case "tide": {
      outline();
      ctx.fillStyle = paint((h) => rising(h) * (1 + look.moving * 0.85 * Math.sin(Math.PI * 2 * (h * 1.7 - look.now * 0.3))));
      ctx.fill();
      return;
    }
    default:
      outline();
      ctx.fillStyle = paint(rising);
      ctx.fill();
  }
}
