import type { GetServerSideProps } from "next";
import Link from "next/link";
import { CertaintyTag } from "@/components/common/CertaintyTag";
import { OverviewNotes } from "@/components/common/PassageFacts";
import { BookContents } from "@/components/public-library/BookContents";
import { GOLD_BUTTON, OUTLINE_BUTTON, ProblemPage, PublicPage, SearchInvitation, TEXT_LINK } from "@/components/public-library/PublicPage";
import type { TocResponse } from "@/lib/api";
import { certaintyTag, factNotes, formatAttribution, formatDate, formatKind } from "@/lib/attribution";
import { parseOverviewNotes } from "@/lib/card-notes";
import { getCollectionMeta } from "@/lib/collections";
import { bookPath, chapterPath, findBook, LIBRARY_PATH } from "@/lib/public-library/address";
import { bookData, bookDescription, bookFacts, bookTitle } from "@/lib/public-library/describe";
import { serve, type Served } from "@/lib/public-library/serve";
import { bookContents, openBooks } from "@/lib/public-library/source";
import { readerHref } from "@/lib/readerNavigation";

export const config = { unstable_runtimeJS: false, maxDuration: 60 };

type Props = { toc: TocResponse };

export const getServerSideProps: GetServerSideProps<Served<Props>> = (context) => serve<Props>(context, async () => {
  const segment = String(context.params?.book ?? "");
  const book = findBook(await openBooks(), segment);
  const toc = book && await bookContents(book);
  if (!toc) return null;
  const path = bookPath(toc.document);
  return path === `${LIBRARY_PATH}/${segment}` ? { page: { toc } } : { moved: path };
});

export default function BookPage(props: Served<Props>) {
  if ("problem" in props) return <ProblemPage {...props} />;
  const { toc } = props;
  const { document } = toc;
  const collection = getCollectionMeta(document.collection);
  const { author, date, translation } = bookFacts(document);
  const certainty = certaintyTag(document.facts?.certainty);
  const kind = formatKind(document.facts);
  const overview = parseOverviewNotes(document.overview_notes);
  // The superseded note names what replaced the text, with no link: that may be a
  // document that has no page.
  const notes = [...(overview ? [] : factNotes(document.facts)), document.facts?.superseded_note?.trim()].filter(Boolean);
  const credit = document.facts?.source_credit?.trim();
  return (
    <PublicPage meta={{
      title: bookTitle(document), description: bookDescription(toc), path: bookPath(document), type: "book", data: bookData(toc),
    }}>
      <nav aria-label="Breadcrumb" className="mb-4 text-xs text-brand-muted">
        <Link href={LIBRARY_PATH} prefetch={false} className={TEXT_LINK}>Library</Link> › {document.title}
      </nav>
      <section className="rounded-lg border border-brand-muted/20 bg-brand-surface p-5 sm:p-7">
        <span className="inline-flex rounded-full border px-2.5 py-1 text-xs font-semibold" style={{ color: collection?.color, borderColor: collection?.color }}>
          {collection?.label ?? document.collection}
        </span>
        <h1 className="mt-3 break-words font-brand text-2xl text-brand-accent sm:text-3xl">{document.title}</h1>
        <p className="mt-1 text-sm text-brand-muted">
          {[author, date, translation].filter(Boolean).join(" · ")}
          {certainty && <CertaintyTag tag={certainty} />}
        </p>
        {kind && <p className="mt-1 text-sm text-brand-muted">{kind}</p>}
        {overview && <OverviewNotes notes={overview} className="mt-3 text-sm" />}
        {notes.map((note) => <p key={note} className="mt-3 text-sm leading-snug text-brand-muted">{note}</p>)}
        <div className="mt-5 flex flex-wrap gap-3">
          <Link href={chapterPath(document, toc.chapters[0])} prefetch={false} className={GOLD_BUTTON}>Start reading</Link>
          <a href={readerHref({ docId: document.id, origin: "library", returnKey: null, guest: true })} rel="nofollow" className={OUTLINE_BUTTON}>Open in the full reader</a>
        </div>
        {credit && <p className="mt-4 text-xs leading-snug text-brand-muted">{credit}</p>}
      </section>
      {(document.works?.length ?? 0) > 0 && (
        <section className="mt-7">
          <h2 className="text-lg font-semibold">Works in this volume</h2>
          <ul className="mt-2 space-y-1.5 text-sm">
            {document.works!.map((work) => {
              const tag = certaintyTag(work.certainty);
              const label = [
                formatAttribution(work.author, { certainty: work.certainty }, null, { certainty: false }),
                formatDate({ date_display: work.date_display, year: work.year }),
              ].filter(Boolean).join(" · ");
              return (
                <li key={work.work_key}>
                  {work.title}
                  {label && <span className="ml-2 text-xs text-brand-muted">{label}</span>}
                  {tag && <CertaintyTag tag={tag} />}
                  {factNotes({ attribution_note: work.attribution_note, notes: work.notes }).map((note) => (
                    <p key={note} className="text-xs leading-snug text-brand-muted">{note}</p>
                  ))}
                </li>
              );
            })}
          </ul>
        </section>
      )}
      <BookContents toc={toc} />
      <SearchInvitation />
    </PublicPage>
  );
}
