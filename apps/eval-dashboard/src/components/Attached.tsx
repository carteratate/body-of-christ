import { CardText } from "./CardText";
import { Grade } from "./Grade";
import type { AttachedCard } from "@/lib/types";

// `relation` names what the CARD is (the runner's stitch.attachment_relation): `answered_by`
// means the card is an objection and these parts are the article's answer, shown below it;
// `answers` means the card is a reply and this is the objection it answers, shown above it.
const RELATION: Record<string, { label: string; part: string }> = {
  answered_by: { label: "Answered by", part: "the article's answer" },
  answers: { label: "Answers this objection", part: "the objection" },
};

export function placeAbove(x: AttachedCard): boolean {
  return x.relation === "answers";
}

export function Attached({ items, rank, where }: { items: AttachedCard[]; rank: number; where: "above" | "below" }) {
  if (!items.length) return null;
  return (
    <ul
      className={`attached ${where}`}
      aria-label={`Context shown ${where} card ${rank}`}
      data-testid={`attached-${where}`}
    >
      {items.map((x) => {
        const rel = RELATION[x.relation ?? ""] ?? { label: x.relation ?? "Attached", part: "attached context" };
        return (
          <li key={x.passage_id}>
            <span className="relation">{rel.label}</span>{" "}
            {x.missing ? (
              <span className="meta">{x.passage_id}: not in this run&apos;s passages</span>
            ) : (
              <>
                <Grade g={x.grade} /> <span className="ref">{x.reference ?? x.document_title}</span>
                <div className="meta">
                  {[x.author, x.document_title].filter(Boolean).join(" · ")}
                  {x.voice ? ` · voice ${x.voice}` : ""}
                  {x.lifecycle !== "live" ? ` · ${x.lifecycle}` : ""}
                </div>
                <CardText c={x} label={`Text of ${rel.part}`} />
              </>
            )}
          </li>
        );
      })}
    </ul>
  );
}
