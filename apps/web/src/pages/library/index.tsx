import type { GetServerSideProps } from "next";
import Link from "next/link";
import { ProblemPage, PublicPage, SearchInvitation, LINK_LIST, TEXT_LINK } from "@/components/public-library/PublicPage";
import { LIBRARY_PATH } from "@/lib/public-library/address";
import { serve, type Served } from "@/lib/public-library/serve";
import { shelves, type Shelf } from "@/lib/public-library/shelves";
import { openBooks } from "@/lib/public-library/source";

// These pages need no scripts: a crawler and a reader get the same whole page.
export const config = { unstable_runtimeJS: false, maxDuration: 60 };

type Props = { shelves: Shelf[] };

export const getServerSideProps: GetServerSideProps<Served<Props>> = (context) => (
  serve<Props>(context, async () => ({ page: { shelves: shelves(await openBooks()) } }))
);

export default function BrowsePage(props: Served<Props>) {
  if ("problem" in props) return <ProblemPage {...props} />;
  const count = props.shelves.reduce((sum, shelf) => sum + shelf.count, 0).toLocaleString("en-US");
  return (
    <PublicPage meta={{
      title: "Catholic books to read in full | TheoCorpus",
      description: `${count} works to read in full, free: ${props.shelves.map((shelf) => shelf.label).join(", ")}.`,
      path: LIBRARY_PATH,
      type: "website",
    }}>
      <h1 className="font-brand text-2xl text-brand-accent sm:text-3xl">Books to read in full</h1>
      <p className="mt-2 text-sm text-brand-muted">{count} works, by collection and author.</p>
      <nav aria-label="Collections" className="mt-5 flex flex-wrap gap-x-5 gap-y-3 text-sm">
        {props.shelves.map((shelf) => <a key={shelf.key} href={`#${shelf.key}`} className={TEXT_LINK}>{shelf.label}</a>)}
      </nav>
      {props.shelves.map((shelf) => (
        <section key={shelf.key} id={shelf.key} className="mt-10" aria-labelledby={`${shelf.key}-heading`}>
          <div className="mb-4 flex items-center gap-3 border-b border-brand-surface pb-2">
            <h2 id={`${shelf.key}-heading`} className="rounded-full border px-2.5 py-0.5 text-xs font-semibold" style={{ color: shelf.color, borderColor: shelf.color }}>
              {shelf.label}
            </h2>
            <span className="text-xs text-brand-muted">{shelf.count.toLocaleString("en-US")} {shelf.count === 1 ? "work" : "works"}</span>
          </div>
          {shelf.authors.map((author) => (
            <div key={author.name ?? ""} className="mb-5">
              {author.name && <h3 className="mb-1 text-sm font-semibold text-brand-primary">{author.name}</h3>}
              <ul className={`${LINK_LIST} ${shelf.key === "bible" ? "grid grid-cols-2 gap-x-6 sm:grid-cols-3" : ""}`}>
                {author.books.map((book) => (
                  <li key={book.path} className="py-1.5 text-sm leading-snug">
                    <Link href={book.path} prefetch={false}>{book.title}</Link>
                    {book.detail && <span className="ml-2 text-xs text-brand-muted">{book.detail}</span>}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </section>
      ))}
      <SearchInvitation />
    </PublicPage>
  );
}
