import type { GetServerSideProps } from "next";
import { LibraryPage } from "@/components/public-library/LibraryPage";
import { ProblemPage } from "@/components/public-library/PublicPage";
import { PublicDocumentReader, type PublicReader } from "@/components/reader/DocumentReader";
import type { TocEntry, TocResponse } from "@/lib/api";
import { bookPath, chapterPath, findBook, keyFromSegments, LIBRARY_PATH } from "@/lib/public-library/address";
import { chapterData, chapterDescription, chapterTitle, characterCount, isShort, type PageFacts } from "@/lib/public-library/describe";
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

  return { page: {
    reader: { chapter, chapters: toc.chapters, heldTexts: toc.held_texts ?? [], bookPath: bookPath(toc.document) },
    meta: {
      title: chapterTitle(toc, entry), description: chapterDescription(toc, entry, chapter.passages),
      path, data: chapterData(toc, entry), noindex: isShort(characterCount(chapter.passages)),
    },
  } };
});

/** The reader itself, open at a chapter, with the chapter's text already in it. */
export default function ChapterPage(props: Served<Props>) {
  if ("problem" in props) return <ProblemPage {...props} />;
  const { reader, meta } = props;
  const { document, chapter_key: chapter } = reader.chapter;
  return (
    <LibraryPage meta={meta} type="article" readerPath={readerHref({ docId: document.id, origin: "library", returnKey: null, chapter, guest: true })}>
      <PublicDocumentReader key={meta.path} initial={reader} />
    </LibraryPage>
  );
}
