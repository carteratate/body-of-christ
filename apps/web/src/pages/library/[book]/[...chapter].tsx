import type { GetServerSideProps } from "next";
import { useCallback, useState } from "react";
import { LibraryPage } from "@/components/public-library/LibraryPage";
import { ProblemPage } from "@/components/public-library/ProblemPage";
import { PublicDocumentReader, type OnPublicChapter, type PublicReader } from "@/components/reader/DocumentReader";
import type { TocEntry, TocResponse } from "@/lib/api";
import { chapterPath, findBook, keyFromSegments, LIBRARY_PATH } from "@/lib/public-library/address";
import { warmChapterNames } from "@/lib/public-library/chapter-names";
import { chapterData, chapterDescription, chapterTitle, characterCount, isSecondBible, isShort, type PageFacts } from "@/lib/public-library/describe";
import { serve, type Answer, type Served } from "@/lib/public-library/serve";
import { bookChapter, bookContents, movedChapter, openBooks, type OpenBook } from "@/lib/public-library/source";
import { readerHref } from "@/lib/readerNavigation";

export const config = { maxDuration: 60 };

type Props = { reader: PublicReader; meta: PageFacts };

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
  return { page: {
    reader: {
      chapter, neighbours: toc.chapters.filter((_, i) => i === index - 1 || i === index + 1),
      place: { index, total: toc.chapters.length }, heldTexts: toc.held_texts ?? [],
    },
    meta: {
      title: chapterTitle(toc, entry), description: chapterDescription(toc, entry, chapter.passages),
      path, data: chapterData(toc, entry), noindex: isSecondBible(toc.document) || isShort(characterCount(chapter.passages)),
    },
  } };
});

/** The reader itself, open at a chapter, with the chapter's text already in it. */
export default function ChapterPage(props: Served<Props>) {
  return "problem" in props ? <ProblemPage {...props} /> : <OpenChapter key={props.meta.path} {...props} />;
}

function OpenChapter({ reader, meta }: Props) {
  const { document, chapter_key: first } = reader.chapter;
  const [shown, setShown] = useState({ chapter: first, path: meta.path, title: meta.title });
  // The address and title follow the reader, so a copied link or a reload keeps the place.
  // The entry in the browser's history is replaced, never added: Back leaves the book for
  // where the reader came from, as in the rest of the reader. The router's own record of
  // the entry is kept with the new address, so coming back to it opens that chapter.
  const follow = useCallback<OnPublicChapter>((entry, contents) => {
    if (contents) warmChapterNames(contents); // for the next one's title
    const path = chapterPath(document, entry);
    const title = entry.chapter_key === first ? meta.title
      : chapterTitle({ document, chapters: contents ?? [entry] }, entry);
    setShown((before) => (before.path === path && before.title === title ? before : { chapter: entry.chapter_key, path, title }));
    if (window.location.pathname !== path) window.history.replaceState({ ...window.history.state, url: path, as: path }, "", path);
  }, [document, first, meta.title]);
  return (
    <LibraryPage
      meta={{ ...meta, title: shown.title, path: shown.path }}
      type="article"
      readerPath={readerHref({ docId: document.id, origin: "library", returnKey: null, chapter: first, guest: true })}
    >
      <PublicDocumentReader initial={reader} onChapter={follow} />
    </LibraryPage>
  );
}
