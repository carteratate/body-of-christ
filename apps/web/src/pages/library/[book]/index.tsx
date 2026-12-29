import type { GetServerSideProps } from "next";
import { LibraryPage } from "@/components/public-library/LibraryPage";
import { ProblemPage } from "@/components/public-library/PublicPage";
import { DocumentOverview, type PublicOverview } from "@/components/reader/DocumentOverview";
import { ReaderMobileStatusHeader } from "@/components/reader/ReaderMobileStatusHeader";
import { bookPath, chapterPath, findBook, LIBRARY_PATH } from "@/lib/public-library/address";
import { bookData, bookDescription, bookTitle, type PageFacts } from "@/lib/public-library/describe";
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
  return { page: {
    overview: { toc, chapterPaths: Object.fromEntries(toc.chapters.map((c) => [c.chapter_key, chapterPath(toc.document, c)])) },
    meta: { title: bookTitle(toc.document), description: bookDescription(toc), path, data: bookData(toc), noindex: false },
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
