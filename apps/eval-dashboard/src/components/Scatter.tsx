import { ms, num } from "@/lib/format";
import type { ArmOverview } from "@/lib/types";

// Median end-to-end time against Q. The leaderboard above is the accessible table for it.
export function Scatter({ arms, profile }: { arms: ArmOverview[]; profile: string }) {
  const pts = arms
    .map((a) => ({ id: a.arm_id, x: a.latency_ms.median, y: a.scores[profile]?.value ?? null }))
    .filter((p): p is { id: string; x: number; y: number } => p.x !== null && p.y !== null);
  if (!pts.length) return <p className="muted">No scored, timed attempts.</p>;
  const W = 600, H = 260, L = 50, B = 36, T = 12, R = 20;
  const xmax = Math.max(...pts.map((p) => p.x)) * 1.15;
  const sx = (x: number) => L + (x / xmax) * (W - L - R);
  const sy = (y: number) => T + (1 - y / 100) * (H - T - B);
  const ticks = [0, 25, 50, 75, 100];
  return (
    <div className="svgwrap">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Scatter of Q against median time per arm">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={sy(t)} y2={sy(t)} stroke="var(--line)" />
            <text x={L - 6} y={sy(t) + 4} textAnchor="end">
              {t}
            </text>
          </g>
        ))}
        <line x1={L} x2={W - R} y1={H - B} y2={H - B} stroke="var(--muted)" />
        <text x={(W + L) / 2} y={H - 6} textAnchor="middle">
          median end-to-end time ({ms(xmax)} at right edge)
        </text>
        <text x={12} y={H / 2} transform={`rotate(-90 12 ${H / 2})`} textAnchor="middle">
          Q ({profile})
        </text>
        {pts.map((p) => (
          <g key={p.id}>
            <circle cx={sx(p.x)} cy={sy(p.y)} r={6} fill="var(--accent)" />
            <text
              x={sx(p.x) > W * 0.6 ? sx(p.x) - 9 : sx(p.x) + 9}
              y={sy(p.y) + 4}
              textAnchor={sx(p.x) > W * 0.6 ? "end" : "start"}
            >
              {p.id} · {num(p.y, 1)} · {ms(p.x)}
            </text>
          </g>
        ))}
      </svg>
      <p className="small muted">
        Cost bubbles are not drawn: {arms.every((a) => a.spend_usd === 0) ? "every arm spent $0." : "step 2D adds them."}
      </p>
    </div>
  );
}
