"use client";

import { useEffect, useId, useRef, useState } from "react";

const OPENED = "theoeval-fig-open";
const DOUBLE_MS = 220;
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
  const opener = useRef<HTMLButtonElement>(null);
  const pending = useRef<ReturnType<typeof setTimeout> | null>(null);
  const records = useRef<HTMLHeadingElement>(null);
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
        title="Open its definition and sources (double-click: straight to its records)"
      >
        {showFigure(f, digits)}
      </button>
      {open && (
        <aside
          className="drawer"
          role="dialog"
          aria-modal="false"
          aria-label={`How ${d?.name ?? f.key} was computed`}
          data-testid="fig-drawer"
        >
          <button type="button" className="close" onClick={close} autoFocus={!toRecords}>
            Close <span className="kbd">Esc</span>
          </button>
          <h3>{d?.name ?? f.key}</h3>
          <p className="big">{showFigure(f, 4)}</p>
          {d && <p>{d.formula}</p>}
          <dl className="facts">
            <dt>Numerator</dt>
            <dd>{f.numerator ?? "—"}</dd>
            <dt>Denominator</dt>
            <dd>{f.denominator ?? "—"}</dd>
            <dt>Scope</dt>
            <dd>{f.scope}</dd>
            <dt>Version</dt>
            <dd>{f.version}</dd>
            {d && (
              <>
                <dt>Range</dt>
                <dd>{d.range}</dd>
              </>
            )}
          </dl>
          <h4>Exclusions ({f.exclusions.length})</h4>
          {f.exclusions.length ? (
            <ul className="small">
              {f.exclusions.map((x, i) => (
                <li key={i}>{x}</li>
              ))}
            </ul>
          ) : (
            <p className="small muted">None.</p>
          )}
          <h4 ref={records} tabIndex={-1} data-testid="fig-records">
            Contributing records ({f.n_contributing})
          </h4>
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
