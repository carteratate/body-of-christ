import type { ReactNode } from "react";
import { certaintyTag, formatAttribution } from "@/lib/attribution";
import { CertaintyTag } from "@/components/common/CertaintyTag";
import { PassageBlocks, textWithNotes } from "@/components/common/PassageBlocks";
import { SCANNED_TEXT_LABEL } from "@/components/common/PassageFacts";
import { RejectedVoice } from "@/components/common/RejectedVoice";
import { parseFootnotes } from "@/lib/footnotes";
import { parseHeadings } from "@/lib/passage-headings";
import { opensWithRole, voiceCaption } from "@/lib/passageRole";
import type { HeldText } from "@/lib/api";
import type { PublicChapter, PublicPassage as Passage } from "@/lib/public-library/source";

const SMALL = "mb-3 text-xs leading-snug text-brand-muted";
const GEORGIA = { fontFamily: "Georgia, serif" };

/** "Chapter 3: On prayer — not on TheoCorpus at present." Unlike the reader's line it
 *  carries no link: these pages send nobody to another site. */
export function HeldNote({ held }: { held: Pick<HeldText, "label" | "heading"> }) {
  return (
    <p className="my-4 rounded-md border border-dashed border-brand-muted/40 px-3 py-2 text-sm leading-snug text-brand-muted" data-held>
      {held.label}: {held.heading} — not on TheoCorpus at present.
    </p>
  );
}

/** The work a chapter belongs to, inside a volume of several, when it has its own
 *  author, a doubtful attribution or a note. */
export function WorkNote({ chapter }: { chapter: PublicChapter }) {
  const key = chapter.passages.find((p) => p.work_key)?.work_key;
  const work = key ? chapter.document.works?.find((item) => item.work_key === key) : undefined;
  if (!work) return null;
  const tag = certaintyTag(work.certainty);
  const author = formatAttribution(work.author, { certainty: work.certainty }, null, { certainty: false });
  const notes = [work.attribution_note?.trim(), work.notes?.trim()].filter(Boolean);
  if (!tag && notes.length === 0 && (!author || author === chapter.document.author)) return null;
  return (
    <div className="mt-2 space-y-1 text-xs leading-snug text-brand-muted">
      <p>{[work.title, author].filter(Boolean).join(" · ")}{tag && <CertaintyTag tag={tag} />}</p>
      {notes.map((note) => <p key={note}>{note}</p>)}
    </div>
  );
}

/**
 * One passage, worded and labelled as the reader does it (`reader/Passage`): who is
 * speaking above the text, its headings, its unit marker. What differs is what a page
 * without scripts needs: footnotes are printed under the passage, older wording opens
 * with a native disclosure, and nothing links to another site.
 */
export function PublicPassage({ passage, history, opensChapter, recordedBy }: {
  passage: Passage;
  /** Older wording this passage replaced. */
  history: Passage[];
  opensChapter: boolean;
  /** The document's author, named as the recorder of a condemned writer's document. */
  recordedBy: string | null;
}) {
  const voice = voiceCaption(passage);
  const headings = parseHeadings(passage.headings, passage.content);
  const footnotes = parseFootnotes(passage.footnotes, passage.content);
  const textClass = "mb-3 whitespace-pre-wrap break-words text-[length:var(--reader-font-size)] leading-[1.8] text-brand-primary";
  const unitMarker = (text: string): ReactNode => (
    passage.unit_label && !voice && !opensWithRole(text, passage.unit_label)
      ? <sup className="mr-1 text-brand-muted" style={{ fontSize: 10 }}>{passage.unit_label}</sup>
      : null
  );
  return (
    <div id={passage.anchor} data-passage>
      {passage.passage_author && <p className="mb-1 text-xs font-medium text-brand-muted">{passage.passage_author}</p>}
      <RejectedVoice caption={voice} recordedBy={recordedBy}>
        {headings.length > 0 ? (
          <PassageBlocks
            surface="reader" content={passage.content} headings={headings} footnotes={footnotes}
            className={textClass} style={GEORGIA} hideChapterTitle={opensChapter} unitMarker={unitMarker}
          />
        ) : (
          <p className={textClass} style={GEORGIA}>
            {unitMarker(passage.content)}
            {textWithNotes(passage.content, 0, passage.content.length, footnotes)}
          </p>
        )}
      </RejectedVoice>
      {footnotes.length > 0 && (
        <p className={SMALL} data-footnotes>
          <span className="sr-only">Notes: </span>
          {footnotes.map((note, index) => (
            <span key={`${note.n}-${index}`}>{index > 0 && " "}<sup className="text-brand-accent">{note.n}</sup> {note.text}</span>
          ))}
        </p>
      )}
      {passage.text_status === "unofficial_english" && (
        <p className={SMALL}>Unofficial English translation (L’Osservatore Romano). The Latin text is official.</p>
      )}
      {passage.note && <p className={SMALL}>{passage.note}</p>}
      {history.map((older) => (
        <details key={older.id} className="mb-3 text-brand-muted">
          <summary className="cursor-pointer text-xs">Earlier text, no longer in force</summary>
          <p className="mt-1 whitespace-pre-wrap border-l-2 border-brand-muted/30 pl-3 text-sm leading-relaxed" style={GEORGIA}>
            {textWithNotes(older.content, 0, older.content.length, [])}
          </p>
        </details>
      ))}
    </div>
  );
}

/** "Text from a scanned edition", once for the chapter rather than under every passage. */
export function ScannedNote({ passages }: { passages: Passage[] }) {
  const scanned = passages.filter((p) => p.text_source === "ocr").length;
  if (scanned === 0) return null;
  return <p className="mt-2 text-xs text-brand-muted">{scanned === passages.length ? SCANNED_TEXT_LABEL : `Partly ${SCANNED_TEXT_LABEL.toLowerCase()}`}</p>;
}
