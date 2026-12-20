"use client";

import { useEffect, useRef, useState } from "react";
import type { Definition, Figure } from "@/lib/types";

export function showFigure(f: Figure, digits = 2): string {
  const v = f.value;
  if (v === null || v === undefined) return "—";
  if (f.unit === "usd") return `$${v.toFixed(v !== 0 && v < 0.01 ? 5 : 4)}`;
  if (f.unit === "ms") return v >= 1000 ? `${(v / 1000).toFixed(2)} s` : `${Math.round(v)} ms`;
  return Number.isInteger(v) ? String(v) : v.toFixed(digits);
}

// Every number opens its drill-down: definition, numerator, denominator, scope, version,
// exclusions and the records it came from. A button, so it works by keyboard; Escape closes.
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
  const opener = useRef<HTMLButtonElement>(null);
  const d = defs[f.key];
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
        onClick={() => setOpen(true)}
        data-testid={testid}
        title="Open its definition and sources"
      >
        {showFigure(f, digits)}
      </button>
      {open && (
        <aside
          className="drawer"
          role="dialog"
          aria-modal="false"
          aria-label={`How ${d?.label ?? f.key} was worked out`}
          data-testid="fig-drawer"
        >
          <button type="button" className="close" onClick={close} autoFocus>
            Close <span className="kbd">Esc</span>
          </button>
          <h3>{d?.label ?? f.key}</h3>
          <p className="big">{showFigure(f, 4)}</p>
          {d && <p data-testid="fig-plain">{d.plain}</p>}
          <h4>How it was worked out</h4>
          {d && (
            <p className="small">
              {d.name}: {d.formula}
            </p>
          )}
          <dl className="facts">
            <dt>Counted</dt>
            <dd>{f.numerator ?? "—"}</dd>
            <dt>Out of</dt>
            <dd>{f.denominator ?? "—"}</dd>
            <dt>Over</dt>
            <dd>{f.scope}</dd>
            {d && (
              <>
                <dt>Possible values</dt>
                <dd>{d.range}</dd>
              </>
            )}
            <dt>Method version</dt>
            <dd>{f.version}</dd>
          </dl>
          <h4>Left out ({f.exclusions.length})</h4>
          {f.exclusions.length ? (
            <ul className="small">
              {f.exclusions.map((x, i) => (
                <li key={i}>{x}</li>
              ))}
            </ul>
          ) : (
            <p className="small muted">Nothing was left out.</p>
          )}
          <h4>Records it was worked out from ({f.n_contributing})</h4>
          <p className="small muted">The searches, grades and calls behind this number, by their ids.</p>
          <ul className="small ids">
            {f.contributing.map((c) => (
              <li key={c}>
                <code>{c}</code>
              </li>
            ))}
          </ul>
          {f.n_contributing > f.contributing.length && (
            <p className="small muted">First {f.contributing.length} shown.</p>
          )}
        </aside>
      )}
    </>
  );
}
