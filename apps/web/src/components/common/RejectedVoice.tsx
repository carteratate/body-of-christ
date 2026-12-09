import type { ReactNode } from "react";
import type { VoiceCaption } from "@/lib/passageRole";

/**
 * A passage in another voice, set off as someone else's words: a muted caption above, and
 * the text as a quotation, with a rule down its left side and in italics. Shown only
 * where the passage text is shown, never in a collapsed header (Carter, 12 Nov 2026).
 *
 * - rejected (2.4d): a position the document rejects — "Condemned proposition 10 · a
 *   position the document rejects".
 * - condemned (5.6a, Carter 9 Dec 2026): a document by a writer the Church condemned,
 *   which a history records — "Letter of Arius to Eusebius of Nicomedia · by a writer the
 *   Church condemned; recorded by Socrates Scholasticus". `recordedBy` is the document's
 *   author, the historian; without one the caption stops after "condemned".
 *
 * With no caption it renders its children untouched, so every other passage is as before.
 * Tokens only, so both themes take it as they are.
 */
export function RejectedVoice({ caption, recordedBy = null, children }: {
  caption: VoiceCaption | null;
  recordedBy?: string | null;
  children: ReactNode;
}) {
  if (!caption) return <>{children}</>;
  const historian = recordedBy?.trim();
  const says = caption.voice === "condemned"
    ? `by a writer the Church condemned${historian ? `; recorded by ${historian}` : ""}`
    : "a position the document rejects";
  return (
    <>
      <p className="mb-1 text-xs text-brand-muted">
        <span className="font-semibold">{caption.label}</span> · {says}
      </p>
      <div className="border-l-2 border-brand-muted/60 pl-3 italic" data-voice={caption.voice}>
        {children}
      </div>
    </>
  );
}

/** The muted caption above an opened passage naming its role in its document
 *  ("Objection 1", "Reply to Objection 2"), for a passage that is not in another voice. */
export function RoleCaption({ role }: { role: string }) {
  return <p className="mb-1 text-xs font-semibold text-brand-muted">{role}</p>;
}
