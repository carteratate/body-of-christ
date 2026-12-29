import Link from "next/link";
import type { ContentsNode, TocEntry, TocResponse } from "@/lib/api";
import { placeHeldTexts } from "@/lib/held-texts";
import { chapterPath } from "@/lib/public-library/address";
import { HeldNote } from "./PublicPassage";
import { LINK_LIST } from "./PublicPage";

/** A link to every chapter: under the document's own headings when it has a contents
 *  tree (the Summa), else a list in reading order, with a note where a text is left out. */
export function BookContents({ toc }: { toc: TocResponse }) {
  const { document, chapters } = toc;
  const byKey = new Map(chapters.map((chapter) => [chapter.chapter_key, chapter]));
  const inTree = new Set<string>();
  const collect = (nodes: ContentsNode[]) => nodes.forEach((node) => {
    if (node.children.length === 0) inTree.add(node.chapter_key);
    collect(node.children);
  });
  collect(toc.contents ?? []);
  // Chapters no leaf of the tree opens (the Summa's prologues) are listed after it.
  const listed = toc.contents?.length ? chapters.filter((chapter) => !inTree.has(chapter.chapter_key)) : chapters;
  const link = (chapter: TocEntry, label: string) => (
    <Link href={chapterPath(document, chapter)} prefetch={false}>{label}</Link>
  );
  const branch = (nodes: ContentsNode[]) => (
    <ul>
      {nodes.map((node) => {
        const chapter = byKey.get(node.chapter_key);
        return (
          <li key={node.key}>
            {node.children.length > 0
              ? <details><summary>{node.short_label}</summary>{branch(node.children)}</details>
              : chapter ? link(chapter, node.short_label) : node.short_label}
          </li>
        );
      })}
    </ul>
  );
  const bible = document.collection === "bible";
  return (
    <section className="mt-7" aria-labelledby="contents-heading">
      <h2 id="contents-heading" className="text-lg font-semibold">Contents</h2>
      {toc.contents?.length ? <div className={`-ml-4 mt-3 text-sm leading-snug [&_li]:py-1 [&_summary]:cursor-pointer [&_ul]:pl-4 ${LINK_LIST}`}>{branch(toc.contents)}</div> : null}
      {toc.contents?.length && listed.length > 0 ? <h3 className="mt-6 text-sm font-semibold">Prologues and other sections</h3> : null}
      <ol className={`mt-3 ${bible ? "flex flex-wrap gap-2" : `space-y-1 text-sm leading-snug ${LINK_LIST}`}`}>
        {placeHeldTexts(listed, toc.held_texts ?? []).map((item) => item.kind === "held"
          ? <li key={item.held.key}><HeldNote held={item.held} /></li>
          : (
            <li key={item.entry.chapter_key} className={bible ? undefined : "break-words py-1"}>
              {bible ? (
                <Link href={chapterPath(document, item.entry)} prefetch={false} aria-label={item.entry.chapter_label} className="flex h-11 min-w-11 items-center justify-center rounded-md border border-brand-muted/25 bg-brand-surface px-2 text-sm hover:border-brand-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent">
                  {/(\d+)\s*$/.exec(item.entry.chapter_label)?.[1] ?? item.entry.chapter_label}
                </Link>
              ) : link(item.entry, item.entry.chapter_label)}
            </li>
          ))}
      </ol>
    </section>
  );
}
