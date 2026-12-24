import type { Card } from "@/lib/types";

// A passage's stored text, under the read API's rules: only a live passage shows text, an
// excerpt-only passage shows its whole stored passage and says so, and anything withheld
// says why.
export function CardText({ c, label = "Text", open = false }: { c: Card; label?: string; open?: boolean }) {
  if (typeof c.text === "string") {
    return (
      <details className="text" open={open}>
        <summary>
          {label}
          {c.excerpt_only ? <span className="muted small"> · excerpt only: the stored passage, no more</span> : null}
        </summary>
        <p>{c.text}</p>
      </details>
    );
  }
  return <div className="meta">{c.text_withheld ?? "Text not held locally."}</div>;
}
