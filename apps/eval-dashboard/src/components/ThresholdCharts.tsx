"use client";

import { useState } from "react";
import { GRADE_ROWS } from "@/lib/selection";
import { at2, colour, extent, place } from "@/lib/thresholds";
import type { ThresholdMeasure, ThresholdSetup } from "@/lib/types";

const [W, H, L, R, T, B] = [640, 300, 48, 14, 14, 44];
const GRADES = GRADE_ROWS.filter(([g]) => g !== "ungraded");

export function Key({ items }: { items: { colour: string; text: string }[] }) {
  return (
    <p className="small" style={{ display: "flex", flexWrap: "wrap", gap: "0.25rem 0.9rem", margin: "0.25rem 0" }}>
      {items.map((i) => (
        <span key={i.text}>
          <span aria-hidden style={{ display: "inline-block", width: 14, height: 10, borderRadius: 2, background: i.colour, marginRight: 5 }} />
          {i.text}
        </span>
      ))}
    </p>
  );
}
export const GradeKey = () => <Key items={GRADES.map(([g, name]) => ({ colour: `var(--g${g})`, text: `${g} ${name.toLowerCase()}` }))} />;

// One measure for every setup at every threshold. Pointing at the chart reads all setups there;
// a click or a drag moves the page's threshold.
export function ThresholdCurves({
  grid, setups, order, measure, cutoff, limit, onPick,
}: {
  grid: number[];
  setups: ThresholdSetup[];
  /** Every setup's key, so a colour stays with its setup when others are hidden. */
  order: string[];
  measure: { key: string } & ThresholdMeasure;
  cutoff: number;
  /** The most the site's rules allow, when it fits in the picture. */
  limit: number | null;
  onPick: (t: number) => void;
}) {
  const [over, setOver] = useState<number | null>(null);
  const [ylo, yhi] = extent(setups.map((s) => s.curves[measure.key]));
  const last = grid[grid.length - 1];
  const sx = (t: number) => L + (t / last) * (W - L - R);
  const sy = (v: number) => T + (1 - (v - ylo) / (yhi - ylo)) * (H - T - B);
  const read = (e: React.PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - box.left) / box.width) * W;
    return grid[place(grid, ((x - L) / (W - L - R)) * last)];
  };
  const here = over ?? cutoff;
  const k = place(grid, here);
  return (
    <div className="svgwrap" style={{ maxWidth: "min(900px, 100%)" }} data-testid="threshold-curves">
      <Key items={setups.map((s) => ({ colour: colour(order.indexOf(s.key)), text: s.title }))} />
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`${measure.label} at every threshold; the table below gives the values at ${at2(cutoff)}`}
        style={{ touchAction: "pan-y", cursor: "ew-resize", display: "block" }}
        onPointerMove={(e) => {
          const t = read(e);
          setOver(t);
          if (e.buttons === 1) onPick(t);
        }}
        onPointerDown={(e) => onPick(read(e))}
        onPointerLeave={() => setOver(null)}
      >
        {[0, 1, 2, 3, 4].map((i) => {
          const v = ylo + ((yhi - ylo) * i) / 4;
          return (
            <g key={i}>
              <line x1={L} x2={W - R} y1={sy(v)} y2={sy(v)} stroke="var(--line)" />
              <text x={L - 6} y={sy(v) + 4} textAnchor="end">
                {v.toFixed(yhi - ylo < 12 ? 1 : 0)}
              </text>
            </g>
          );
        })}
        {[0, 0.2, 0.4, 0.6, 0.8].map((t) => (
          <text key={t} x={sx(t)} y={H - B + 18} textAnchor="middle">
            {t.toFixed(1)}
          </text>
        ))}
        <text x={(W + L) / 2} y={H - 6} textAnchor="middle">
          threshold: the score a passage needs
        </text>
        {limit !== null && limit < yhi && limit > ylo && <line x1={L} x2={W - R} y1={sy(limit)} y2={sy(limit)} stroke="var(--muted)" strokeDasharray="2 4" />}
        <line x1={sx(cutoff)} x2={sx(cutoff)} y1={T} y2={H - B} stroke="var(--fg)" strokeDasharray="4 3" />
        {over !== null && <line x1={sx(over)} x2={sx(over)} y1={T} y2={H - B} stroke="var(--muted)" />}
        {setups.map((s) => {
          const c = colour(order.indexOf(s.key));
          const pts = s.curves[measure.key].map((v, i) => (v === null ? null : `${sx(grid[i])},${sy(v)}`)).filter(Boolean);
          const v = s.curves[measure.key][k];
          return (
            <g key={s.key} data-setup={s.key}>
              <polyline points={pts.join(" ")} fill="none" stroke={c} strokeWidth={2} strokeLinejoin="round" />
              {v !== null && <circle cx={sx(grid[k])} cy={sy(v)} r={4.5} fill={c} stroke="var(--card)" strokeWidth={2} />}
            </g>
          );
        })}
      </svg>
      <p className="small" data-testid="readout" aria-live="off">
        <strong>At {at2(here)}:</strong>{" "}
        {setups.map((s) => `${s.title} ${s.curves[measure.key][k]?.toFixed(1) ?? "—"}`).join(" · ")} ({measure.unit})
      </p>
    </div>
  );
}

const BINS = 20;

// How many candidates of each grade got each score: one small chart a setup, all to one height.
export function ScoreBars({ setup, cutoff, top }: { setup: ThresholdSetup; cutoff: number; top: number }) {
  const bars = setup.meaning.bars;
  const [w, h, l, b] = [420, 190, 34, 30];
  const bw = (w - l - 6) / BINS;
  const sy = (n: number) => 8 + (1 - n / top) * (h - 8 - b);
  return (
    <div className="svgwrap">
      <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`${setup.title}: how many candidate passages got each score, by grade; the table below gives the middle scores`}>
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line x1={l} x2={w - 6} y1={sy(top * f)} y2={sy(top * f)} stroke="var(--line)" />
            <text x={l - 5} y={sy(top * f) + 4} textAnchor="end">
              {Math.round(top * f)}
            </text>
          </g>
        ))}
        {Array.from({ length: BINS }, (_, i) => {
          let below = 0;
          const words = GRADES.map(([g, name]) => `${bars[g]?.[i] ?? 0} ${name.toLowerCase()}`).join(", ");
          return (
            <g key={i}>
              <title>{`Scores ${at2(i / BINS)} to ${at2((i + 1) / BINS)}: ${words}`}</title>
              <rect x={l + i * bw} y={8} width={bw} height={h - 8 - b} fill="transparent" />
              {GRADES.map(([g]) => {
                const n = bars[g]?.[i] ?? 0;
                const y = sy(below + n);
                const tall = sy(below) - y;
                below += n;
                return n ? <rect key={g} x={l + i * bw + 1} y={y} width={bw - 2} height={Math.max(0.5, tall - 1)} fill={`var(--g${g})`} /> : null;
              })}
            </g>
          );
        })}
        <line x1={l + cutoff * BINS * bw} x2={l + cutoff * BINS * bw} y1={4} y2={h - b} stroke="var(--fg)" strokeDasharray="4 3" strokeWidth={1.5} />
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <text key={t} x={l + t * BINS * bw} y={h - b + 16} textAnchor={t === 1 ? "end" : "middle"}>
            {t}
          </text>
        ))}
      </svg>
    </div>
  );
}

/** The cards one lower step lets in, as a bar of their grades. */
export function GradeBar({ grades, scale }: { grades: Record<string, number>; scale: number }) {
  return (
    <span style={{ display: "inline-flex", gap: 2, height: 12, width: 150, verticalAlign: "middle" }} aria-hidden>
      {GRADES.map(([g]) => (grades[g] ? <span key={g} style={{ width: `${(100 * grades[g]) / scale}%`, background: `var(--g${g})`, borderRadius: 2 }} /> : null))}
    </span>
  );
}
