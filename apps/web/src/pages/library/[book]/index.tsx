import type { GetServerSideProps } from "next";
import { LibraryPage } from "@/components/public-library/LibraryPage";
import { setChapterLinks } from "@/components/public-library/ChapterLinks";
import { ProblemPage } from "@/components/public-library/ProblemPage";
import { DocumentOverview, topOfTree, treeSummary, type PublicOverview } from "@/components/reader/DocumentOverview";
import { ReaderMobileStatusHeader } from "@/components/reader/ReaderMobileStatusHeader";
import { bookPath, chapterPath, findBook, LIBRARY_PATH } from "@/lib/public-library/address";
import { chapterNames } from "@/lib/public-library/chapter-names";
import { bookData, bookDescription, bookTitle, isSecondBible, type PageFacts } from "@/lib/public-library/describe";
import { serve, type Served } from "@/lib/public-library/serve";
import { bookContents, openBooks } from "@/lib/public-library/source";
import { readerHref } from "@/lib/readerNavigation";

export const config = { maxDuration: 60 };

type Props = { overview: PublicOverview; meta: PageFacts };

export const getServerSideProps: GetServerSideProps<Served<Props>> = (context) => serve<Props>(context, async () => {
  const segment = String(context.params?.book ?? "");
  const book = findBook(await openBooks(), segment);
  const toc = book && await bookContents(book);
  if (!toc) return null;
  const path = bookPath(toc.document);
  if (path !== `${LIBRARY_PATH}/${segment}`) return { moved: path };
  const names = chapterNames(toc.chapters);
  setChapterLinks(context.res, toc.chapters.map((c) => ({
    path: chapterPath(toc.document, c), name: names.get(c.chapter_key)!.name })));
  return { page: {
    // A contents tree goes without its lower levels, which the page loads as it opens.
    overview: toc.contents?.length
      ? { toc: { ...toc, chapters: toc.chapters.slice(0, 1), contents: topOfTree(toc.contents) }, treeSummary: treeSummary(toc.contents) }
      : { toc },
    meta: { title: bookTitle(toc.document), description: bookDescription(toc), path, data: bookData(toc), noindex: isSecondBible(toc.document) },
  } };
});

/** The reader's own page for a work, with its contents already in it. */
export default function BookPage(props: Served<Props>) {
  if ("problem" in props) return <ProblemPage {...props} />;
  const { overview, meta } = props;
  const docId = overview.toc.document.id;
  return (
    <LibraryPage meta={meta} type="book" readerPath={readerHref({ docId, origin: "library", returnKey: null, guest: true })}>
      <DocumentOverview key={docId} docId={docId} isGuest mobileHeader={<ReaderMobileStatusHeader />} initial={overview} />
    </LibraryPage>
  );
}
