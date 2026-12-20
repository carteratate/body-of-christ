"use client";

import { useState } from "react";
import { showFigure } from "./Fig";
import type { OverviewView } from "@/lib/types";

type Arm = OverviewView["arms_data"][number];
const AXES = {
  latency_median: "typical time",
  latency_p95: "slow-case time",
  cost_per_attempt: "cost per search",
  first_attempt_success: "worked first time",
} as const;
type Axis = keyof typeof AXES;

// Q against a chosen axis; bubble area is estimated cost. The leaderboard is its table.
export function Pareto({ arms }: { arms: Arm[] }) {
  const [x, setX] = useState<Axis>("latency_median");
  const pts = arms
    .map((a) => ({ a, x: a[x].value, y: a.Q.value, c: a.cost_per_attempt.value ?? 0 }))
    .filter((p): p is { a: Arm; x: number; y: number; c: number } => p.x !== null && p.y !== null);
  if (!pts.length)
    return <p className="muted">No setup has an overall score in this run, so there is nothing to plot.</p>;
  const W = 640,
    H = 300,
    L = 46,
    B = 40,
    T = 14,
    R = 16;
  const xmax = Math.max(...pts.map((p) => p.x)) * 1.1 || 1;
  const ys = pts.map((p) => p.y);
  const ymin = Math.max(0, Math.floor(Math.min(...ys) / 10) * 10 - 5);
  const ymax = Math.min(100, Math.ceil(Math.max(...ys) / 10) * 10 + 5);
  const cmax = Math.max(...pts.map((p) => p.c)) || 1;
  const sx = (v: number) => L + (v / xmax) * (W - L - R);
  const sy = (v: number) => T + (1 - (v - ymin) / (ymax - ymin || 1)) * (H - T - B);
  const ticks = [ymin, (ymin + ymax) / 2, ymax];
  return (
    <div className="svgwrap">
      <label className="small">
        Across the bottom{" "}
        <select
          value={x}
          onChange={(e) => setX(e.target.value as Axis)}
          aria-label="What the chart shows across the bottom"
        >
          {Object.entries(AXES).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </label>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`Overall score against ${AXES[x]} for each setup; the table above lists the same values`}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={sy(t)} y2={sy(t)} stroke="var(--line)" />
            <text x={L - 6} y={sy(t) + 4} textAnchor="end">
              {t.toFixed(0)}
            </text>
          </g>
        ))}
        <text x={(W + L) / 2} y={H - 8} textAnchor="middle">
          {AXES[x]} (right edge {showFigure({ ...pts[0].a[x], value: xmax })})
        </text>
        <text x={12} y={H / 2} transform={`rotate(-90 12 ${H / 2})`} textAnchor="middle">
          overall score
        </text>
        {pts.map((p) => {
          const r = 4 + 10 * Math.sqrt(p.c / cmax);
          const right = sx(p.x) > W * 0.65;
          return (
            <g key={p.a.arm_id}>
              <circle
                cx={sx(p.x)}
                cy={sy(p.y)}
                r={r}
                fill={p.a.filtered_out.length ? "none" : p.a.frontier ? "var(--accent)" : "var(--g2)"}
                fillOpacity={0.7}
                stroke="var(--fg)"
                strokeDasharray={p.a.filtered_out.length ? "3 2" : undefined}
                strokeWidth={p.a.frontier ? 1.5 : 0.5}
              />
              <text x={right ? sx(p.x) - r - 3 : sx(p.x) + r + 3} y={sy(p.y) + 4} textAnchor={right ? "end" : "start"}>
                {p.a.arm_id}
              </text>
            </g>
          );
        })}
      </svg>
      <p className="small muted">
        Coloured with a heavy outline: a best trade-off (no other setup is at least as good on score, time and cost, and
        better on one). A bigger bubble costs more per search. Hollow and dashed: set aside by a filter above. A best
        trade-off is not proof the difference is real.
      </p>
    </div>
  );
}
