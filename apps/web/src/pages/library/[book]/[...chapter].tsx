import type { GetServerSideProps } from "next";
import Link from "next/link";
import { Fragment } from "react";
import { CertaintyTag } from "@/components/common/CertaintyTag";
import { OverviewNotes } from "@/components/common/PassageFacts";
import { OUTLINE_BUTTON, ProblemPage, PublicPage, SearchInvitation, TEXT_LINK } from "@/components/public-library/PublicPage";
import { HeldNote, PublicPassage, ScannedNote, WorkNote } from "@/components/public-library/PublicPassage";
import type { HeldText, TocEntry, TocResponse } from "@/lib/api";
import { certaintyTag } from "@/lib/attribution";
import { parseOverviewNotes } from "@/lib/card-notes";
import { heldAfter, heldBeforeFirst } from "@/lib/held-texts";
import { bookPath, chapterPath, findBook, keyFromSegments, LIBRARY_PATH } from "@/lib/public-library/address";
import { bookFacts, chapterData, chapterDescription, chapterTitle, characterCount, isShort, type PageFacts } from "@/lib/public-library/describe";
import { serve, type Answer, type Served } from "@/lib/public-library/serve";
import { bookChapter, bookContents, movedChapter, openBooks, type OpenBook, type PublicChapter } from "@/lib/public-library/source";
import { readerHref } from "@/lib/readerNavigation";

export const config = { unstable_runtimeJS: false, maxDuration: 60 };

type Props = {
  chapter: PublicChapter;
  meta: PageFacts;
  heldTexts: HeldText[];
  previous: { path: string; label: string } | null;
  next: { path: string; label: string } | null;
};

const entryFor = (toc: TocResponse, key: string): TocEntry | undefined => (
  toc.chapters.find((chapter) => chapter.chapter_key === key)
);

/** Where an address whose chapter is gone leads, if that is another open chapter. */
async function movedTo(books: OpenBook[], book: OpenBook, key: string): Promise<Answer<Props>> {
  // No key holds a control character, and the database refuses to be asked for one.
  const place = key && !/\p{Cc}/u.test(key) ? await movedChapter(book, key) : null;
  const target = place && books.find((open) => open.id === place.documentId);
  const toc = target && await bookContents(target);
  const entry = toc && place && entryFor(toc, place.chapterKey);
  return entry ? { moved: chapterPath(toc.document, entry) } : null;
}

export const getServerSideProps: GetServerSideProps<Served<Props>> = (context) => serve<Props>(context, async () => {
  const segment = String(context.params?.book ?? "");
  const segments = [context.params?.chapter ?? []].flat();
  const books = await openBooks();
  const book = findBook(books, segment);
  const toc = book && await bookContents(book);
  if (!toc) return null;
  const key = keyFromSegments(segments);
  const entry = entryFor(toc, key);
  if (!entry) return movedTo(books, book, key);
  const path = chapterPath(toc.document, entry);
  if (path !== [LIBRARY_PATH, segment, ...segments.map((s, i) => (
    // The label's "~" is written plainly; the key's own segments are encoded as `chapterPath` does.
    i === 0 ? s.split("~").map(encodeURIComponent).join("~") : encodeURIComponent(s)
  ))].join("/")) return { moved: path };
  const chapter = await bookChapter(book, key);
  if (!chapter) return null;

  const index = toc.chapters.indexOf(entry);
  const neighbour = (at: number) => {
    const other = toc.chapters[at];
    return other ? { path: chapterPath(toc.document, other), label: other.chapter_label } : null;
  };
  const held = toc.held_texts ?? [];
  const anchors = new Set(chapter.passages.map((passage) => passage.anchor));
  return { page: {
    chapter,
    meta: {
      title: chapterTitle(toc, entry), description: chapterDescription(toc, entry, chapter.passages),
      path, data: chapterData(toc, entry), noindex: isShort(characterCount(chapter.passages)),
    },
    heldTexts: held.filter((text) => (text.after_anchor === null ? index === 0 : anchors.has(text.after_anchor))),
    previous: neighbour(index - 1),
    next: neighbour(index + 1),
  } };
});

function Neighbours({ previous, next }: Pick<Props, "previous" | "next">) {
  return (
    <nav aria-label="Chapters" className="mt-8 grid gap-3 border-t border-brand-surface pt-5 sm:grid-cols-2">
      {previous
        ? <Link href={previous.path} prefetch={false} rel="prev" className={OUTLINE_BUTTON}>‹ {previous.label}</Link>
        : <span />}
      {next && <Link href={next.path} prefetch={false} rel="next" className={OUTLINE_BUTTON}>{next.label} ›</Link>}
    </nav>
  );
}

export default function ChapterPage(props: Served<Props>) {
  if ("problem" in props) return <ProblemPage {...props} />;
  const { chapter, meta, heldTexts, previous, next } = props;
  const { document, passages } = chapter;
  const { author, date, translation } = bookFacts(document);
  const certainty = certaintyTag(document.facts?.certainty);
  // What the reader must know before reading: only the notes that are cautions.
  const cautions = (parseOverviewNotes(document.overview_notes) ?? []).filter((note) => note.kind);
  const superseded = document.facts?.superseded_note?.trim();
  const credit = document.facts?.source_credit?.trim();
  const ids = new Set(passages.map((passage) => passage.id));
  const replaced = (id: string | null | undefined) => Boolean(id && ids.has(id));
  const opening = passages.find((passage) => !replaced(passage.superseded_by))?.id;
  return (
    <PublicPage meta={{ ...meta, type: "article" }}>
      <article className="mx-auto max-w-[640px]">
        <nav aria-label="Breadcrumb" className="mb-4 text-xs text-brand-muted">
          <Link href={LIBRARY_PATH} prefetch={false} className={TEXT_LINK}>Library</Link>
          {" › "}
          <Link href={bookPath(document)} prefetch={false} className={TEXT_LINK}>{document.title}</Link>
        </nav>
        <header className="mb-6">
          <p className="text-sm text-brand-muted">
            <Link href={bookPath(document)} prefetch={false} className="rounded font-medium text-brand-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent">{document.title}</Link>
            {[author, date, translation].filter(Boolean).map((fact) => ` · ${fact}`).join("")}
            {certainty && <CertaintyTag tag={certainty} />}
          </p>
          <h1 className="mt-2 break-words text-xl font-semibold text-brand-primary sm:text-2xl" style={{ fontFamily: "Georgia, serif" }}>{chapter.chapter_label}</h1>
          <WorkNote chapter={chapter} />
          {cautions.length > 0 && <OverviewNotes notes={cautions} className="mt-2 text-xs" />}
          {superseded && <p className="mt-2 text-xs leading-snug text-brand-muted">{superseded}</p>}
          <ScannedNote passages={passages} />
          <p className="mt-3 text-sm">
            <a href={readerHref({ docId: document.id, origin: "library", returnKey: null, chapter: chapter.chapter_key, guest: true })} rel="nofollow" className={TEXT_LINK}>Open this place in the full reader</a>
          </p>
        </header>
        <div data-chapter-text>
          {heldBeforeFirst(heldTexts).map((held) => <HeldNote key={held.key} held={held} />)}
          {passages.map((passage) => (
            <Fragment key={passage.id}>
              {!replaced(passage.superseded_by) && (
                <PublicPassage
                  passage={passage}
                  history={passages.filter((older) => older.superseded_by === passage.id)}
                  opensChapter={passage.id === opening}
                  recordedBy={document.author}
                />
              )}
              {heldAfter(passage.anchor, heldTexts).map((held) => <HeldNote key={held.key} held={held} />)}
            </Fragment>
          ))}
        </div>
        {credit && <p className="mt-6 text-xs leading-snug text-brand-muted">{credit}</p>}
        <Neighbours previous={previous} next={next} />
        <SearchInvitation />
      </article>
    </PublicPage>
  );
}
