import type { Definition } from "@/lib/types";

// Every score label opens its definition. A <details> works without JavaScript and by keyboard.
export function Def({ k, defs, label }: { k: string; defs: Record<string, Definition>; label?: string }) {
  const d = defs[k];
  if (!d) return <>{label ?? k}</>;
  return (
    <span>
      {label ?? k}
      <details className="def">
        <summary aria-label={`What ${d.label} means`}>ⓘ</summary>
        <div role="note">
          <strong>{d.label}</strong>
          <p>{d.plain}</p>
          <p className="muted">
            {d.name}: {d.formula}
          </p>
          <p className="muted">Scope: {d.scope}</p>
          <p className="muted">Range: {d.range}</p>
        </div>
      </details>
    </span>
  );
}
