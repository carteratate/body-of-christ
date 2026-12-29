/**
 * The ways a funnel can be drawn. Each is a shape (how it narrows on the way up) and a paint.
 * `STYLES` is the list being compared; the one chosen will be the only one kept.
 */
export type Rgb = readonly [number, number, number];
type Ctx = CanvasRenderingContext2D;

export const rgba = (c: Rgb, alpha: number) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${alpha.toFixed(3)})`;
export const lerp = (a: number, b: number, p: number) => a + (b - a) * p;
export const mix = (a: Rgb, b: Rgb, p: number): Rgb => [lerp(a[0], b[0], p), lerp(a[1], b[1], p), lerp(a[2], b[2], p)];

type Shape = "sweep" | "straight";
type Paint = "glow" | "threads" | "glass" | "beam";

export const STYLES = [
  { key: "soft", name: "Soft light", note: "The one you chose.", shape: "sweep", paint: "glow" },
  { key: "threads", name: "Threads", note: "Fine strands drawn together, like cloth gathered into a knot.", shape: "sweep", paint: "threads" },
  { key: "glass", name: "Glass", note: "Clear, with only the edges drawn.", shape: "sweep", paint: "glass" },
  { key: "beams", name: "Window light", note: "Straight beams, like sun through stained glass. Colours mix where they cross.", shape: "sweep", paint: "beam" },
  { key: "motes", name: "Light + specks", note: "The same beams, with specks of passages rising inside them.", shape: "sweep", paint: "beam", motes: true },
] as const satisfies readonly { key: string; name: string; note: string; shape: Shape; paint: Paint; motes?: boolean }[];
export type FunnelStyle = (typeof STYLES)[number]["key"];

export const styleOf = (key: FunnelStyle): { shape: Shape; paint: Paint; motes?: boolean } => STYLES.find((s) => s.key === key) ?? STYLES[0];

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

interface Mouth { readonly x0: number; readonly x1: number; readonly y: number }
interface Goal { readonly x: number; readonly y: number; readonly tip: number }

/** How far up a beam is fully lit when its front is at `height`: the front itself is soft. */
export const lit = (height: number) => height * (1 - 0.3 * (1 - height ** 3));

/** Light from the whole of the mouth, aimed at the bubble: straight sides that just touch it,
 *  and a level, soft front that climbs. It has no end of its own to look stuck on. */
function beam(ctx: Ctx, mouth: Mouth, goal: Goal, height: number, low: Rgb, high: Rgb, alpha: number, light: boolean) {
  const touch = (x: number, turn: 1 | -1) => {
    const dx = goal.x - x, dy = goal.y - mouth.y;
    const away = Math.max(goal.tip + 0.01, Math.hypot(dx, dy));
    const angle = Math.atan2(dy, dx) + turn * Math.asin(goal.tip / away);
    const length = Math.sqrt(away ** 2 - goal.tip ** 2);
    return [x + Math.cos(angle) * length, mouth.y + Math.sin(angle) * length] as const;
  };
  ctx.beginPath();
  ctx.moveTo(mouth.x0, mouth.y);
  ctx.lineTo(...touch(mouth.x0, -1));
  ctx.lineTo(...touch(mouth.x1, 1));
  ctx.lineTo(mouth.x1, mouth.y);
  const fill = ctx.createLinearGradient(0, mouth.y, 0, lerp(mouth.y, goal.y, height));
  const solid = lit(height);
  const colour = (h: number, strength: number) => rgba(mix(low, high, h), Math.min(1, alpha * (0.6 - 0.1 * h) * strength));
  fill.addColorStop(0, colour(0, 1));
  fill.addColorStop(solid / height, colour(solid, 1));
  if (height < 1) {
    fill.addColorStop((solid / height + 1) / 2, colour(height, 0.42));
    fill.addColorStop(1, colour(height, 0));
  }
  const before = ctx.globalCompositeOperation;
  ctx.globalCompositeOperation = light ? "multiply" : "lighter";
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.globalCompositeOperation = before;
}

/** Seconds after the light lands by which the last speck is in. */
export const LATE = 0.3;
const part = (n: number) => n - Math.floor(n);
/** The same scattered value, 0 to 1, for the same speck every time. */
const scatter = (n: number, seed: number) => part(Math.sin(n * 127.1 + seed * 311.7) * 43758.5);

/** How far up a beam its specks may be: into the soft front, but behind the very edge. */
const reach = (height: number) => (lit(height) + height) / 2;

/** What a beam's specks follow. `begin`: how long after the beam set off its step had finished
 *  and its light was out of the bubble it leaves; `landed`: when the light lands. Both are
 *  Infinity until known. `front`, `behind`: how far the light had come at `begin`, and just before.
 *  `rim`: how much of the way that bubble covers, so specks start at its edge, in sight. */
export interface Flow { readonly begin: number; readonly landed: number; readonly front: number; readonly behind: number; readonly rim: number }

const BLINK = 0.02;

export function flowOf(climb: (age: number) => number, known: number, landed: number, rim: number): Flow {
  if (!Number.isFinite(landed)) return { begin: Infinity, landed, front: 0, behind: 0, rim };
  let begin = Math.max(0, known);
  if (reach(climb(begin)) < rim) {
    let late = landed;
    for (let i = 0; i < 12; i++) { const mid = (begin + late) / 2; if (reach(climb(mid)) < rim) begin = mid; else late = mid; }
  }
  return { begin, landed, front: reach(climb(begin)), behind: reach(climb(begin - BLINK)), rim };
}

/** One of a beam's specks: how far up it is, where across the beam (-1 to 1), how visible.
 *  Each beam has one set. While its step runs they climb with the light, at its pace, each
 *  keeping its own place behind the front; once it has finished, the same ones rush in. */
export function speck(n: number, of: number, seed: number, height: number, age: number, { begin, landed, front, behind, rim }: Flow) {
  const place = (n + scatter(n, seed)) / of;
  const across = part(n * 0.618 + seed * 0.271 + 0.25 * scatter(n + 50, seed)) * 2 - 1;
  // From here on, 0 is where this speck comes into sight and 1 is the bubble it is going to.
  const edge = rim * Math.sqrt(1 - (across * 0.9) ** 2);
  const seen = (h: number) => (h - edge) / (1 - edge);
  // Out of the library the climb can be long, so they fill the beam and never quite stand still.
  // Out of a bubble it is short, and they lift off one after another.
  const own = 0.12 + 0.6 * (1 - place);
  const drift = (h: number, at: number) => (rim === 0
    ? h * lerp(own, 0.88, 1 - Math.exp(-Math.max(0, at) / 9))
    : 0.75 * Math.max(0, seen(h) - (0.03 + 0.38 * place) * (1 - rim)));
  let up: number;
  if (age <= begin) up = drift(reach(height), age);
  else {
    const from = begin > 0 ? drift(front, begin) : 0;
    const setOff = from > 0 ? begin : begin + (0.04 + 0.16 * place) * (landed - begin);
    const length = landed + LATE * place - setOff;
    const q = (age - setOff) / length;
    if (q <= 0 || q >= 1) return null;
    const pace = from > 0 ? (from - drift(behind, begin - BLINK)) / BLINK : 0;
    // From the library: a slow start and a fast finish, further apart than in the short beams.
    const steady = Math.min(1 - from, Math.max(pace * length, rim === 0 ? 0.15 * (1 - from) : 0));
    up = from + steady * q + (1 - from - steady) * q ** (rim === 0 ? 2.6 : 1.6);
  }
  // A short beam is crossed in fewer frames, so its specks fade over more of it.
  const [fadeIn, fadeOut] = rim === 0 ? [0.08, 0.08] : [0.16, 0.12];
  const shown = Math.min(1, up / fadeIn, (seen(reach(height)) - up) / fadeOut);
  return shown <= 0 ? null : { up: edge + (1 - edge) * up, across, shown };
}

/** Specks rising in straight lines inside a beam, each to its own place in the bubble. */
export function specks(
  ctx: Ctx, mouth: Mouth, goal: Goal, height: number, colour: Rgb, alpha: number, light: boolean,
  flow: Flow & { count: number; seed: number; age: number },
) {
  if (height <= 0.02 || flow.age <= 0) return;
  const middle = (mouth.x0 + mouth.x1) / 2, half = (mouth.x1 - mouth.x0) / 2;
  const tone = light ? mix(colour, [0, 0, 0], 0.25) : mix(colour, [255, 255, 255], 0.42);
  for (let n = 0; n < flow.count; n++) {
    const s = speck(n, flow.count, flow.seed, height, flow.age, flow);
    if (!s) continue;
    const x = lerp(middle + s.across * half * 0.92, goal.x + s.across * goal.tip * 0.6, s.up);
    const size = n % 3 ? 1.8 : 2.6;
    ctx.fillStyle = rgba(tone, alpha * s.shown);
    ctx.fillRect(x - size / 2, lerp(mouth.y, goal.y, s.up) - size / 2, size, size);
  }
}

/** A funnel growing out of a wide mouth toward a bubble, its front `height` (0 to 1) of the way
 *  there. The front is rounded and `tip` in radius: the size the bubble has at that moment, so
 *  the two grow together and meet as one circle. The whole funnel is reshaped as it climbs,
 *  always narrowing from its mouth to its front, so it is never a finished shape uncovered. */
export function funnel(
  ctx: Ctx, mouth: Mouth, goal: Goal,
  height: number, low: Rgb, high: Rgb, alpha: number, look: FunnelLook,
) {
  if (height <= 0.002 || alpha <= 0.004) return;
  if (look.paint === "beam") return beam(ctx, mouth, goal, height, low, high, alpha, look.light);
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
    default:
      outline();
      ctx.fillStyle = paint((h) => alpha * (0.3 + 0.7 * h));
      ctx.fill();
  }
}
