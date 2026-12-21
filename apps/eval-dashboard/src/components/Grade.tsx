import { gradeLabel } from "@/lib/format";

export function Grade({ g }: { g: number | null }) {
  return (
    <span className={`grade ${g === null ? "gu" : `g${g}`}`} title={`Grade ${gradeLabel(g)}`}>
      {g === null ? "?" : g}
    </span>
  );
}

const ORDER = ["4", "3", "2", "1", "0", "unjudged"] as const;

export function Hist({ h }: { h: Record<string, number> }) {
  const max = Math.max(1, ...ORDER.map((k) => h[k] ?? 0));
  const text = ORDER.filter((k) => h[k])
    .map((k) => (k === "unjudged" ? `${h[k]} not graded` : `${h[k]} graded ${k}`))
    .join(", ");
  return (
    <span title={text || "none"} aria-label={text || "none"}>
      <span className="hist" aria-hidden>
        {ORDER.map((k) => (
          <span
            key={k}
            className={k === "unjudged" ? "" : `g${k}`}
            style={{
              height: `${((h[k] ?? 0) / max) * 100}%`,
              background: k === "unjudged" ? "var(--muted)" : `var(--g${k})`,
            }}
          />
        ))}
      </span>{" "}
      <span className="small muted">
        {text
          ? text.split(", ").map((t, i) => (
              <span key={t} style={{ display: "block", whiteSpace: "nowrap" }}>
                {t}
                {i < text.split(", ").length - 1 ? "," : ""}
              </span>
            ))
          : "—"}
      </span>
    </span>
  );
}
