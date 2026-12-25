"use client";

import { useState } from "react";
import { AXES, plotted, type AxisKey } from "@/lib/models";
import type { ModelRow } from "@/lib/types";

const ACROSS: AxisKey[] = ["seconds", "slow", "step_cost", "search_cost", "first_try"];
const UPWARD: AxisKey[] = ["original", "balanced", "reader", "base"];
const [W, H, L, B, T, R] = [680, 340, 50, 44, 18, 20];

function ticksOf(lo: number, hi: number): number[] {
  return [0, 1, 2, 3, 4].map((i) => lo + ((hi - lo) * i) / 4);
}

// Quality against time, cost or reliability, for whatever models the run holds. The table below
// it lists the same numbers.
export function ModelTradeoff({ models }: { models: ModelRow[] }) {
  const [x, setX] = useState<AxisKey>("seconds");
  const [y, setY] = useState<AxisKey>("original");
  const pts = plotted(models, x, y);
  const pick = (label: string, value: AxisKey, set: (k: AxisKey) => void, keys: AxisKey[]) => (
    <label style={{ maxWidth: "100%", flexWrap: "wrap" }}>
      {label}{" "}
      <select value={value} style={{ maxWidth: "100%" }} onChange={(e) => set(e.target.value as AxisKey)}>
        {keys.map((k) => (
          <option key={k} value={k}>
            {AXES[k].label}
          </option>
        ))}
      </select>
    </label>
  );
  const controls = (
    <div className="controls">
      {pick("Upward", y, setY, UPWARD)}
      {pick("Across", x, setX, ACROSS)}
    </div>
  );
  if (!pts.length)
    return (
      <div data-testid="tradeoff">
        {controls}
        <p className="empty">No model has both of these numbers yet, so there is nothing to draw.</p>
      </div>
    );
  const [xs, ys] = [pts.map((p) => p.x), pts.map((p) => p.y)];
  const xhi = x === "first_try" ? 100 : Math.max(...xs) * 1.15 || 1;
  const pad = Math.max(1, (Math.max(...ys) - Math.min(...ys)) * 0.25);
  const [ylo, yhi] = [Math.max(0, Math.min(...ys) - pad), Math.min(100, Math.max(...ys) + pad)];
  const sx = (v: number) => L + (v / xhi) * (W - L - R);
  const sy = (v: number) => T + (1 - (v - ylo) / (yhi - ylo || 1)) * (H - T - B);
  const cmax = Math.max(...pts.map((p) => p.m.cost.per_answer_usd ?? 0)) || 1;
  const edge = pts.filter((p) => p.frontier).sort((a, b) => a.x - b.x);
  // Names side-step each other: a label too close to one already placed moves down a line.
  const taken: { x: number; y: number }[] = [];
  const labels = [...pts].sort((a, b) => sy(a.y) - sy(b.y)).map((p) => {
    const right = sx(p.x) > W * 0.6;
    let ly = sy(p.y) + 4;
    while (taken.some((t) => Math.abs(t.y - ly) < 13 && Math.abs(t.x - sx(p.x)) < 220)) ly += 13;
    taken.push({ x: sx(p.x), y: ly });
    return { p, right, ly };
  });
  return (
    <div className="svgwrap" data-testid="tradeoff">
      {controls}
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${AXES[y].label} against ${AXES[x].label} for each model; the table lists the same numbers`}>
        {ticksOf(ylo, yhi).map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={sy(t)} y2={sy(t)} stroke="var(--line)" />
            <text x={L - 6} y={sy(t) + 4} textAnchor="end">
              {t.toFixed(yhi - ylo < 8 ? 1 : 0)}
            </text>
          </g>
        ))}
        {ticksOf(0, xhi).map((t, i) => (
          <text key={t} x={sx(t)} y={H - B + 16} textAnchor={i === 4 ? "end" : "middle"}>
            {AXES[x].show(t)}
          </text>
        ))}
        <text x={(W + L) / 2} y={H - 8} textAnchor="middle">
          {AXES[x].short}
        </text>
        <text x={12} y={H / 2} transform={`rotate(-90 12 ${H / 2})`} textAnchor="middle">
          {AXES[y].short}
        </text>
        <polyline points={edge.map((p) => `${sx(p.x)},${sy(p.y)}`).join(" ")} fill="none" stroke="var(--accent)" strokeDasharray="5 4" />
        {labels.map(({ p, right, ly }) => {
          const r = 5 + 9 * Math.sqrt((p.m.cost.per_answer_usd ?? 0) / cmax);
          return (
            <g key={p.m.key} data-model={p.m.key} data-frontier={p.frontier}>
              <title>{`${p.m.title}: ${AXES[y].show(p.y)}, ${AXES[x].show(p.x)}`}</title>
              <circle
                cx={sx(p.x)}
                cy={sy(p.y)}
                r={r}
                fill={p.frontier ? "var(--accent)" : "var(--g2)"}
                fillOpacity={0.7}
                stroke="var(--fg)"
                strokeWidth={p.m.baseline ? 3 : 0.6}
              />
              <text x={sx(p.x) + (right ? -r - 5 : r + 5)} y={ly} textAnchor={right ? "end" : "start"} fontWeight={p.m.baseline ? 700 : 400}>
                {p.m.title}
              </text>
            </g>
          );
        })}
      </svg>
      <p className="small muted">
        Purple, joined by the dashed line: a best trade-off on these two measures (no other model does at least as well on both and better on
        one). Thick outline and bold name: the model the others are compared with. A bigger circle costs more. Two circles close together may
        differ only by chance: see the ranges in the table.
      </p>
    </div>
  );
}
