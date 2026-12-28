import { copiedCredit, type PassageCard } from "./card-notes";
import { contentWithMarkers, footnotesCopyText, type Footnote } from "./footnotes";
import { voiceCopyLabel } from "./passageRole";
import { stripVerseMarkers } from "./verse-markers";

/** What copying a passage puts on the clipboard: the text, its citation, its notes, then
 *  the credit, which stays last. */
export function passageCopyText({ content, footnotes, citation, role = null, voice, author, collectionLabel, card, sourceCredit }: {
  content: string;
  footnotes: Footnote[];
  citation: string;
  role?: string | null;
  voice: Parameters<typeof voiceCopyLabel>[0];
  author: string | null;
  /** The collection as readers know it, not its key (5.1b.2: `theologians` is
   *  "Theology & Spirituality"). */
  collectionLabel: string;
  card: PassageCard | null;
  sourceCredit: string | null;
}): string {
  // The role goes in the citation, not the body: the body is the passage as written,
  // and the clipboard is the one place this text leaves the app entirely.
  // A condemned writer's document carries the caption's words too (Carter, 10 Dec 2026).
  const bracket = voiceCopyLabel(voice, author);
  const cited = bracket ? `${citation} [${bracket}]` : role ? `${citation}, ${role}` : citation;
  // The rights holder's credit travels with the text (the USCCB requires it after
  // any Catechism excerpt). With a 4.4 card, only the required notice does.
  const credit = copiedCredit(card, sourceCredit);
  const notes = footnotes.length ? `\n\n${footnotesCopyText(footnotes)}` : "";
  const body = footnotes.length ? contentWithMarkers(content, footnotes) : stripVerseMarkers(content);
  return `${body} — ${cited} (${collectionLabel})${notes}${credit ? `\n\n${credit}` : ""}`;
}
