"use client";

import { useEffect, useId, useRef, useState } from "react";
import { plainExclusion } from "@/lib/plain";

const OPENED = "theoeval-fig-open";
const DOUBLE_MS = 220;
import type { Definition, Figure } from "@/lib/types";

// `share`: a 0-1 figure (its definition's range is "0-1") shows as a percentage.
export function showFigure(f: Figure, digits = 2, share = false): string {
  const v = f.value;
  if (v === null || v === undefined) return "—";
  if (share) return `${Math.round(v * 100)}%`;
  if (f.unit === "usd") {
    const m = Math.abs(v);
    return `${v < 0 ? "−" : ""}$${m.toFixed(m !== 0 && m < 0.01 ? 5 : 4)}`;
  }
  if (f.unit === "ms") return v >= 1000 ? `${(v / 1000).toFixed(2)} s` : `${Math.round(v)} ms`;
  return Number.isInteger(v) ? String(v) : v.toFixed(digits);
}

// Every number opens its drill-down: definition, numerator, denominator, scope, version,
// exclusions and the records it came from. A button, so it works by keyboard; Escape closes.
// Double-click is the shortcut to the records: the drawer opens with them in view and focused.
// Opening one drawer closes any other, so there is never a stack of them.
export function Fig({
  f,
  defs,
  digits = 2,
  testid,
}: {
  f: Figure;
  defs: Record<string, Definition>;
  digits?: number;
  testid?: string;
}) {
  const [open, setOpen] = useState(false);
  const [toRecords, setToRecords] = useState(false);
  // Counts double-clicks, so a second one on an open drawer scrolls to the records again.
  const [jumps, setJumps] = useState(0);
  const pending = useRef<ReturnType<typeof setTimeout> | null>(null);
  const records = useRef<HTMLElement>(null);
  const id = useId();
  const show = (jump: boolean) => {
    setToRecords(jump);
    if (jump) setJumps((n) => n + 1);
    setOpen(true);
    window.dispatchEvent(new CustomEvent(OPENED, { detail: id }));
  };
  useEffect(
    () => () => {
      if (pending.current) clearTimeout(pending.current);
    },
    [],
  );
  useEffect(() => {
    const onOther = (e: Event) => {
      if ((e as CustomEvent<string>).detail !== id) setOpen(false);
    };
    window.addEventListener(OPENED, onOther);
    return () => window.removeEventListener(OPENED, onOther);
  }, [id]);
  useEffect(() => {
    if (open && toRecords && records.current) {
      records.current.scrollIntoView({ block: "start" });
      records.current.focus();
    }
  }, [open, toRecords, jumps]);
  const opener = useRef<HTMLButtonElement>(null);
  const d = defs[f.key];
  const share = d?.range === "0-1";
  const close = () => {
    setOpen(false);
    opener.current?.focus(); // back to the number that opened it
  };
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        opener.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);
  return (
    <>
      <button
        type="button"
        ref={opener}
        className="fig"
        onClick={(e) => {
          // A keyboard press (detail 0) opens at once. A mouse click waits a moment for a
          // second click, because the open drawer would cover the number (full width on a
          // phone) and swallow the double-click.
          if (pending.current) clearTimeout(pending.current);
          if (e.detail === 0) return show(false);
          if (e.detail >= 2) return show(true);
          pending.current = setTimeout(() => show(false), DOUBLE_MS);
        }}
        data-testid={testid}
        title="Open what it means and how it was worked out (double-click: straight to its records)"
      >
        {showFigure(f, digits, share)}
      </button>
      {open && (
        <aside
          className="drawer"
          role="dialog"
          aria-modal="false"
          aria-label={`How ${d?.label ?? f.key} was worked out`}
          data-testid="fig-drawer"
        >
          <button type="button" className="close" onClick={close} autoFocus={!toRecords}>
            Close <span className="kbd">Esc</span>
          </button>
          <h3>{d?.label ?? f.key}</h3>
          <p className="big">{showFigure(f, 4, share)}</p>
          {d && <p data-testid="fig-plain">{d.plain}</p>}
          <h4>What it covers</h4>
          <p className="small">
            {f.scope.charAt(0).toUpperCase() + f.scope.slice(1)}
            {share && typeof f.numerator === "number" && Number.isInteger(f.numerator) && f.denominator !== null
              ? ` (${f.numerator} of ${f.denominator})`
              : ""}
            .
          </p>
          <h4>How sure is it?</h4>
          <p className="small" data-testid="fig-uncertainty">
            {f.uncertainty?.interval
              ? `With 95 chances in 100, the score this setup would get on questions like these lies between ${showFigure({ ...f, value: f.uncertainty.interval[0] }, 2, share)} and ${showFigure({ ...f, value: f.uncertainty.interval[1] }, 2, share)}. Two setups whose ranges overlap may not truly differ: the Quality tab's comparison says whether they do. `
              : ""}
            {f.uncertainty?.note ?? "Not worked out for this figure."}
          </p>
          <h4>Left out ({f.exclusions.length})</h4>
          {f.exclusions.length ? (
            <ul className="small">
              {f.exclusions.map((x, i) => (
                <li key={i}>{plainExclusion(x)}</li>
              ))}
            </ul>
          ) : (
            <p className="small muted">Nothing was left out.</p>
          )}
          {d && (
            <details className="small">
              <summary>The exact formula</summary>
              <p>
                {d.name}: {d.formula}
              </p>
              <p className="muted">
                Possible values: {d.range}. Method version {f.version}.
              </p>
            </details>
          )}
          {/* Keyed by the jump count, so a double-click opens it again after the reader closed it. */}
          <details className="small" open={toRecords} key={jumps}>
            <summary ref={records} data-testid="fig-records">
              The records it was worked out from ({f.n_contributing})
            </summary>
            <p className="muted">The searches, grades and calls behind this number, by their ids.</p>
            <ul className="ids">
              {f.contributing.map((c) => (
                <li key={c}>
                  <code>{c}</code>
                </li>
              ))}
            </ul>
            {f.n_contributing > f.contributing.length && <p className="muted">First {f.contributing.length} shown.</p>}
          </details>
        </aside>
      )}
    </>
  );
}
