"use client";

import { GOLD_LIFT } from "@/lib/lift";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { BookOpen } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useAppContext } from "@/components/layout/AppContext";
import { type TocResponse, getReadingProgress, ReaderMovedError, ReaderRemovedError, ReaderRestrictedError, type ContentsNode, type DocumentInfo, type HeldText, type ReadingProgress, type TocEntry } from "@/lib/api";
import { loadToc, loadWholeToc } from "@/lib/reader-cache";
import { ReaderRestrictedNotice } from "./ReaderRestrictedNotice";
import { ReaderRemovedNotice } from "./ReaderRemovedNotice";
import { certaintyTag, formatAttribution, formatDate, formatKind, formatTranslation, factNotes, type WorkInfo } from "@/lib/attribution";
import type { Tombstone } from "@/lib/corpus-lifecycle";
import { CertaintyTag } from "@/components/common/CertaintyTag";
import { ReaderOverviewSkeleton } from "@/components/common/PageSkeletons";
import { SearchField } from "@/components/common/SearchField";
import { SourceCredit } from "@/components/common/SourceLink";
import { OverviewNotes } from "@/components/common/PassageFacts";
import { parseOverviewNotes } from "@/lib/card-notes";
import { canonicalCollectionKey, getCollectionMeta } from "@/lib/collections";
import { LIFT } from "@/lib/lift";
import { hasReaderReturnMarker, isReaderReturnKey, movedReaderHref, parseReaderOrigin, READER_BACK_TARGET, readerSectionCollection } from "@/lib/readerNavigation";
import { NavPendingBar } from "@/components/common/NavPending";
import { ReaderBackButton } from "./ReaderBackButton";
import { useReaderBack } from "./useReaderBack";
import { getGuestSessionToken } from "@/lib/trial";
import { countByKind, normalizeForSearch, UNLOADED } from "@/lib/contents-tree";
import { chapterPath } from "@/lib/public-library/address";
import { ContentsTree } from "./ContentsTree";
import { heldCountLabel, placeHeldTexts, type OverviewEntry } from "@/lib/held-texts";
import { HeldCell } from "./HeldText";

const SECTION_BATCH_SIZE = 30;

const KIND_PLURALS: Record<string, string> = {
  part: "parts", treatise: "treatises", section: "sections", chapter: "chapters",
  question: "questions", article: "articles",
};

/** "6 parts · 612 questions · 3,120 articles", in the order the kinds first appear. */
export function treeSummary(nodes: ContentsNode[]): string {
  return countsSummary(countByKind(nodes));
}

function countsSummary(counts: Iterable<[string, number]>): string {
  return [...counts]
    .filter(([kind]) => kind in KIND_PLURALS)
    .map(([kind, count]) => `${count.toLocaleString()} ${count === 1 ? kind : KIND_PLURALS[kind]}`)
    .join(" · ");
}

/** The rows that stand in for a tree that did not load, now offering another try. */
function relabel(nodes: ContentsNode[]): ContentsNode[] {
  return nodes.map((node) => (node.key.startsWith(UNLOADED)
    ? { ...node, label: "Couldn't load. Try again", short_label: "Couldn't load. Try again" }
    : { ...node, children: relabel(node.children) }));
}

function sectionLanguage(collection: string): { singular: string; plural: string; prompt: string } {
  if (collection === "bible") return { singular: "chapter", plural: "chapters", prompt: "Choose a chapter" };
  if (collection === "catechism") return { singular: "paragraph range", plural: "paragraph ranges", prompt: "Choose a paragraph range" };
  if (collection === "summa") return { singular: "article", plural: "articles", prompt: "Choose an article" };
  if (canonicalCollectionKey(collection) === "church-law") return { singular: "section", plural: "sections", prompt: "Choose a book or section" };
  return { singular: "section", plural: "sections", prompt: "Choose a section" };
}

function bibleChapterLabel(entry: TocEntry): string {
  return entry.chapter_label.match(/(\d+)\s*$/)?.[1] ?? entry.chapter_label;
}

function matchesSection(entry: TocEntry, rawQuery: string, collection: string): boolean {
  const term = normalizeForSearch(rawQuery.trim());
  if (!term) return true;
  if (collection === "catechism" && /^\d+$/.test(term)) {
    const paragraph = Number(term);
    const bounds = entry.chapter_label.match(/(\d[\d,]*)\s*[–—-]\s*(\d[\d,]*)/);
    if (!bounds) return false;
    const start = Number(bounds[1].replaceAll(",", ""));
    const end = Number(bounds[2].replaceAll(",", ""));
    return Number.isFinite(start) && Number.isFinite(end) && paragraph >= start && paragraph <= end;
  }
  return normalizeForSearch(entry.chapter_label).includes(term);
}

function matchesEntry(item: OverviewEntry, rawQuery: string, collection: string): boolean {
  if (item.kind === "chapter") return matchesSection(item.entry, rawQuery, collection);
  const term = normalizeForSearch(rawQuery.trim());
  return !term || normalizeForSearch(`${item.held.label} ${item.held.heading}`).includes(term);
}

interface Props {
  docId: string;
  mobileHeader: ReactNode;
  isGuest?: boolean;
  /** A public page (`/library`): the contents the server already read, so the page
   *  arrives with them, and its chapters have addresses of their own. */
  initial?: PublicOverview;
}

export interface PublicOverview {
  toc: TocResponse;
  /** Set when `toc` holds only the top of a contents tree, which is too long to send in
   *  the page: what the whole tree counts. The rest is loaded as the page opens. */
  treeSummary?: string;
}

function unloadedRow(node: ContentsNode): ContentsNode {
  return { ...node, key: `${UNLOADED}${node.key}`, label: "Loading…", short_label: "Loading…", range_label: null, children: [] };
}

/** A tree the API sent without its lower levels, with a row standing in for each. */
function withUnloadedRows(nodes: ContentsNode[], cut: ReadonlySet<string>): ContentsNode[] {
  return nodes.map((node) => ({
    ...node, children: cut.has(node.key) ? [unloadedRow(node)] : withUnloadedRows(node.children, cut),
  }));
}

/** The first two levels of a tree. Below them one row stands in for what is not sent. */
export function topOfTree(nodes: ContentsNode[], levels = 2): ContentsNode[] {
  return nodes.map((node) => ({
    ...node,
    children: levels > 1 || node.children.length === 0 ? topOfTree(node.children, levels - 1)
      : [unloadedRow(node)],
  }));
}

export function DocumentOverview({ docId, mobileHeader, isGuest = false, initial }: Props) {
  const { token } = useAppContext();
  const params = useSearchParams();
  // Read through a ref: the load effect must not re-run when the router object does.
  const router = useRouter();
  const routerRef = useRef(router);
  const guideBack = params.get("guideBack") === "1";
  const preview = params.get("preview") === "1";
  const originParam = params.get("from");
  const origin = parseReaderOrigin(originParam);
  const question = params.get("question");
  const returnKey = params.get("returnKey");
  const [documentInfo, setDocumentInfo] = useState<DocumentInfo | null>(initial?.toc.document ?? null);
  const [chapters, setChapters] = useState<TocEntry[]>(initial?.toc.chapters ?? []);
  const [contents, setContents] = useState<ContentsNode[] | null>(initial?.toc.contents?.length ? initial.toc.contents : null);
  // Texts of the document read online instead (4.3), in reading order.
  const [held, setHeld] = useState<HeldText[]>(initial?.toc.held_texts ?? []);
  const [progress, setProgress] = useState<ReadingProgress | null>(null);
  const [query, setQuery] = useState("");
  const [visibleLimit, setVisibleLimit] = useState(SECTION_BATCH_SIZE);
  const [resolvedRequest, setResolvedRequest] = useState<string | null>(null);
  const [failedRequest, setFailedRequest] = useState<string | null>(null);
  // The request the API refused because the document is excerpt-only (issue #265).
  const [restricted, setRestricted] = useState<{ request: string; sourceUrl: string | null } | null>(null);
  // The request the API answered 410: the document was removed (2.4a).
  const [removed, setRemoved] = useState<{ request: string; tombstone: Tombstone } | null>(null);
  const [retryKey, setRetryKey] = useState(0);
  // A very long tree, while its lower levels are still to come.
  const [treeState, setTreeState] = useState<"whole" | "loading" | "again" | "failed">(initial?.treeSummary ? "loading" : "whole");
  const [cutSummary, setCutSummary] = useState(initial?.treeSummary);
  const [guestToken, setGuestToken] = useState("");
  const requestRef = useRef(0);
  // Keyed by who is reading, not by the access token itself: the hourly token
  // refresh must not reload the overview, which clears the section search and
  // collapses "Show more". Requests read the current token through a ref.
  const tokenRef = useRef(token);
  const signedIn = Boolean(token);
  const requestKey = `${signedIn ? "signed-in" : guestToken || "signed-out"}:${docId}:${retryKey}`;

  useEffect(() => { tokenRef.current = token; }, [token]);
  useEffect(() => { routerRef.current = router; }, [router]);
  useEffect(() => { if (isGuest) queueMicrotask(() => setGuestToken(getGuestSessionToken())); }, [isGuest]);

  useEffect(() => {
    if (initial) return;
    const requestToken = tokenRef.current;
    if (!signedIn && !guestToken) return;
    const requestId = ++requestRef.current;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10_000);
    // Shared with DocumentReader, so opening a section after this overview (or
    // returning to it) reuses the contents instead of downloading them again.
    const tocRequest = loadToc({ token: requestToken, guestToken: guestToken || undefined }, docId, controller.signal);
    const progressRequest = isGuest ? Promise.resolve(null) : getReadingProgress(requestToken!, docId, controller.signal);

    void tocRequest.then((toc) => {
      if (requestId !== requestRef.current) return;
      setDocumentInfo(toc.document);
      setChapters(toc.chapters);
      const cut = toc.contents?.length ? toc.contents_cut : null;
      setContents(!toc.contents?.length ? null
        : cut ? withUnloadedRows(toc.contents, new Set(cut.keys)) : toc.contents);
      setCutSummary(cut ? countsSummary(Object.entries(cut.counts)) : undefined);
      setTreeState(cut ? "loading" : "whole");
      setHeld(toc.held_texts ?? []);
      setProgress(null);
      setQuery("");
      setVisibleLimit(SECTION_BATCH_SIZE);
      setFailedRequest(null);
      setResolvedRequest(requestKey);

      void progressRequest.then((nextProgress) => {
        if (
          requestId === requestRef.current
          && nextProgress
          && toc.chapters.some((entry) => entry.chapter_key === nextProgress.chapter_key)
        ) setProgress(nextProgress);
      }).catch(() => undefined);
    }).catch((caught) => {
      if (requestId !== requestRef.current) return;
      if (caught instanceof ReaderMovedError) {
        // The document moved: open where it went, keeping how the reader was entered.
        routerRef.current.replace(movedReaderHref(caught.redirect, { origin, question, returnKey, isGuest, guideBack, preview }));
        return;
      }
      if (caught instanceof ReaderRestrictedError) setRestricted({ request: requestKey, sourceUrl: caught.sourceUrl });
      if (caught instanceof ReaderRemovedError) setRemoved({ request: requestKey, tombstone: caught.tombstone });
      setFailedRequest(requestKey);
    });

    void Promise.allSettled([tocRequest, progressRequest]).then(() => clearTimeout(timeout));

    return () => {
      clearTimeout(timeout);
      controller.abort();
      requestRef.current += 1;
    };
  }, [docId, guestToken, guideBack, initial, isGuest, origin, preview, question, requestKey, retryKey, returnKey, signedIn]);

  // The rest of a very long tree.
  useEffect(() => {
    if ((treeState !== "loading" && treeState !== "again") || (!signedIn && !guestToken)) return;
    const controller = new AbortController();
    const timeout = setTimeout(() => { controller.abort(); setTreeState("failed"); }, 30_000);
    loadWholeToc({ token: tokenRef.current, guestToken: guestToken || undefined }, docId, controller.signal).then((toc) => {
      if (controller.signal.aborted) return;
      // All of it, so that nothing here describes an older version than the tree. A public
      // page's own copy leaves out what such a page may not name, so there it stays.
      if (!initial) {
        setDocumentInfo(toc.document);
        setHeld(toc.held_texts ?? []);
      }
      setChapters(toc.chapters);
      setContents(toc.contents?.length ? toc.contents : null);
      setCutSummary(undefined);
      setTreeState("whole");
    }, () => { if (!controller.signal.aborted) setTreeState(treeState === "loading" ? "again" : "failed"); }).finally(() => clearTimeout(timeout));
    return () => { clearTimeout(timeout); controller.abort(); };
  }, [docId, guestToken, initial, signedIn, treeState]);
  const shownContents = useMemo(() => (contents && treeState === "failed" ? relabel(contents) : contents), [contents, treeState]);

  const loading = !initial && resolvedRequest !== requestKey && failedRequest !== requestKey;
  const error = failedRequest === requestKey;

  // Chapters, and the held texts in their places among them.
  const matchingChapters = useMemo(() => {
    if (contents) return [];   // the tree does its own filtering
    return placeHeldTexts(chapters, held)
      .filter((item) => matchesEntry(item, query, documentInfo ? readerSectionCollection(documentInfo) : ""));
  }, [chapters, contents, documentInfo, held, query]);
  // A Bible book shows every chapter at once: its grid is small boxes, and the
  // longest book (Psalms, 150) still fits. Other documents load in batches.
  const visibleChapters = documentInfo?.collection === "bible" ? matchingChapters : matchingChapters.slice(0, visibleLimit);

  /** A chapter's own address, on a public page. Without its label it still redirects. */
  function pathOf(key: string): string | undefined {
    if (!initial) return undefined;
    return chapterPath(initial.toc.document, {
      chapter_key: key, chapter_label: chapters.find((entry) => entry.chapter_key === key)?.chapter_label ?? "" });
  }

  function openChapter(chapterKey: string, anchor?: string | null) {
    const path = pathOf(chapterKey);
    if (path) {
      router.push(anchor ? `${path}#anchor-${anchor}` : path);
      return;
    }
    const next = new URLSearchParams({ from: origin, chapter: chapterKey });
    if (question) next.set("question", question);
    if (anchor) next.set("anchor", anchor);
    if (isReaderReturnKey(returnKey)) next.set("returnKey", returnKey);
    if (isGuest && params.get("preview") === "1") next.set("preview", "1");
    if (isGuest && params.get("guideBack") === "1") next.set("guideBack", "1");
    const destination = `${isGuest ? "/reader/guest" : "/reader"}/${encodeURIComponent(docId)}?${next.toString()}`;
    // Same route, different search params: the History API skips the server
    // round trip that router.push/replace would make (see DocumentReader).
    // Replace only when this tab entered through an in-app link (a live marker),
    // so Back returns to that page. A key without a marker (a cmd-click tab, a
    // pasted URL) pushes, so browser Back returns to this overview.
    if (hasReaderReturnMarker(returnKey, origin)) window.history.replaceState(null, "", destination);
    else window.history.pushState(null, "", destination);
  }

  const { goBack, pending: backPending } = useReaderBack({ isGuest, origin, question, returnKey, preview: params.get("preview") === "1" });

  const backLabel = READER_BACK_TARGET[origin];

  if (loading) return <ReaderOverviewSkeleton />;

  if (error && removed?.request === requestKey) {
    return (
      <ReaderRemovedNotice
        tombstone={removed.tombstone}
        header={mobileHeader}
        onBack={goBack}
        backPending={backPending}
        isGuest={isGuest}
      />
    );
  }

  if (error && restricted?.request === requestKey) {
    return (
      <ReaderRestrictedNotice
        sourceUrl={restricted.sourceUrl}
        header={mobileHeader}
        onBack={goBack}
        backPending={backPending}
      />
    );
  }

  if (error || !documentInfo || chapters.length === 0) {
    return (
      <div className="flex h-full flex-col bg-brand-bg">
        {mobileHeader}
        <div className="flex flex-1 flex-col items-center justify-center gap-4 px-6 text-center">
          <p className="text-sm text-brand-muted">This document overview couldn&apos;t be loaded.</p>
          <div className="flex gap-4">
            <button type="button" onClick={goBack} aria-busy={backPending || undefined} className="relative text-sm text-brand-muted hover:text-brand-primary">← Back<NavPendingBar pending={backPending} /></button>
            <button type="button" onClick={() => setRetryKey((value) => value + 1)} className="text-sm font-medium text-brand-accent hover:underline">Retry</button>
          </div>
        </div>
      </div>
    );
  }

  const collectionMeta = getCollectionMeta(documentInfo.collection);
  const language = sectionLanguage(readerSectionCollection(documentInfo));
  // With held texts among them the cells are not all sections.
  const entryPlural = held.length > 0 ? "entries" : language.plural;
  const facts = documentInfo.facts ?? null;
  const attribution = [
    formatAttribution(documentInfo.author, facts),
    formatDate(facts, documentInfo.year),
    // Without facts the line is today's, code and all.
    facts ? formatTranslation(facts.translation ?? documentInfo.translation) : documentInfo.translation,
  ].filter(Boolean).join(" · ");
  const certainty = certaintyTag(facts?.certainty);
  const kind = formatKind(facts);
  // A document a 4.4 publish wrote names its document-wide notes, with their kinds, in
  // place of the facts' notes.
  const overviewNotes = parseOverviewNotes(documentInfo.overview_notes);
  const notes = overviewNotes ? [] : factNotes(facts);
  const superseded = facts?.superseded_note?.trim() || null;
  const works = documentInfo.works ?? [];
  const credit = facts?.source_credit?.trim() || null;

  return (
    <div className="flex h-full min-w-0 flex-col bg-brand-bg">
      {mobileHeader}
      <div className="flex-1 overflow-y-auto">
        <main className="mx-auto w-full min-w-0 max-w-3xl px-4 py-5 sm:px-6 sm:py-7">
          <ReaderBackButton label={`Back to ${backLabel}`} onClick={goBack} pending={backPending} className="mb-5 w-fit" />

          <section className="rounded-lg border border-brand-muted/20 bg-brand-surface p-5 sm:p-7">
            <span className="inline-flex rounded-full border px-2.5 py-1 text-xs font-semibold" style={{ color: collectionMeta?.color, borderColor: collectionMeta?.color }}>
              {collectionMeta?.label ?? documentInfo.collection}
            </span>
            <h1 className="mt-3 font-brand text-2xl font-semibold text-brand-accent sm:text-3xl">{documentInfo.title}</h1>
            {attribution && (
              <p className="mt-1 text-sm text-brand-muted">
                {attribution}
                {certainty && <span className="ml-2 rounded border border-brand-muted/40 px-1 text-[11px]">{certainty}</span>}
              </p>
            )}
            {kind && <p className="mt-1 text-sm text-brand-muted" data-testid="document-kind">{kind}</p>}
            {overviewNotes && <OverviewNotes notes={overviewNotes} className="mt-3 text-sm" />}
            {(notes.length > 0 || superseded) && (
              <div className="mt-3 space-y-1 text-sm leading-snug text-brand-muted">
                {notes.map((note) => <p key={note}>{note}</p>)}
                {superseded && (
                  <p>
                    {superseded}
                    {facts?.superseded_by && !isGuest && (
                      <> <a href={movedReaderHref({ document_id: facts.superseded_by }, { origin, question, returnKey: null, isGuest, guideBack: false, preview: false })} className="text-brand-accent hover:underline">Read the current text</a></>
                    )}
                  </p>
                )}
              </div>
            )}
            {works.length > 0 && <WorksList works={works} />}
            <p className="mt-3 text-sm text-brand-muted">
              {documentInfo.chunk_count.toLocaleString()} passages · {contents
                ? cutSummary ?? treeSummary(contents)
                : `${chapters.length.toLocaleString()} ${chapters.length === 1 ? language.singular : language.plural}`}
              {held.length > 0 && ` · ${heldCountLabel(held.length)}`}
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              {progress && (
                <button type="button" onClick={() => openChapter(progress.chapter_key)} className={`inline-flex min-h-11 items-center gap-2 rounded-md bg-brand-accent px-4 py-2 text-sm font-semibold text-brand-bg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-primary ${GOLD_LIFT}`}>
                  <BookOpen size={17} aria-hidden="true" /> Continue at {progress.chapter_label}
                </button>
              )}
              {/* With saved progress, "Continue at" is the only action: the contents below
                  already lead back to the beginning. */}
              {!progress && (
                <button type="button" onClick={() => openChapter(chapters[0].chapter_key)} className={`min-h-11 rounded-md bg-brand-accent px-4 py-2 text-sm font-medium text-brand-bg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent ${GOLD_LIFT}`}>
                  Start reading
                </button>
              )}
            </div>
            {credit && <SourceCredit text={credit} />}
          </section>

          {contents ? (
          <section className="mt-7 rounded-lg border border-brand-muted/20 bg-brand-surface p-4 sm:p-6" aria-labelledby="overview-contents-heading">
            <div className="mb-3">
              <h2 id="overview-contents-heading" className="text-lg font-semibold text-brand-primary">Contents</h2>
              <p className="mt-1 text-xs text-brand-muted">Expand a part to find a place, or search the headings.</p>
            </div>
            <SearchField className="mb-3" label="Search contents" value={query} onChange={setQuery} placeholder="Search contents" />
            {/* Every branch starts closed, so a reader picks a Part first; "Continue at"
                resumes saved progress. */}
            <ContentsTree
              key={documentInfo.id}
              nodes={shownContents ?? contents}
              filter={query}
              rest={treeState === "whole" ? undefined : treeState === "failed" ? "failed" : "loading"}
              onRetry={() => setTreeState("loading")}
              onOpen={(node) => {
                if (!node.key.startsWith(UNLOADED)) openChapter(node.chapter_key, node.anchor);
                else if (treeState === "failed") setTreeState("loading");
              }}
            />
            {/* No document with a tree holds texts today: until one does, they are a
                flat list under it rather than placed in the tree. */}
            {held.length > 0 && (
              <div className="mt-5">
                <h3 className="text-sm font-semibold text-brand-primary">Read online</h3>
                <div className="mt-2 grid min-w-0 gap-2 sm:grid-cols-2">
                  {held.map((text) => <HeldCell key={text.key} held={text} />)}
                </div>
              </div>
            )}
          </section>
          ) : (
          <section className="mt-7 rounded-lg border border-brand-muted/20 bg-brand-surface p-4 sm:p-6" aria-labelledby="overview-contents-heading">
            <div className="mb-3">
              <h2 id="overview-contents-heading" className="text-lg font-semibold text-brand-primary">{language.prompt}</h2>
              <p className="mt-1 text-xs text-brand-muted">Open directly at the place you want to read.</p>
            </div>

            {chapters.length + held.length > 12 && (
              <SearchField
                className="mb-4"
                label={`Search ${language.plural}`}
                value={query}
                onChange={(value) => {
                  setQuery(value);
                  setVisibleLimit(SECTION_BATCH_SIZE);
                }}
                placeholder={`Search ${language.plural}`}
              />
            )}

            {matchingChapters.length === 0 ? (
              <div className="rounded-md border border-brand-muted/20 bg-brand-surface px-4 py-8 text-center">
                <p className="text-sm text-brand-muted">No {entryPlural} match that search.</p>
                <button type="button" onClick={() => { setQuery(""); setVisibleLimit(SECTION_BATCH_SIZE); }} className="mt-2 text-sm text-brand-accent hover:underline">Clear search</button>
              </div>
            ) : (
              <>
                {documentInfo.collection === "bible" ? (
                  <div className="grid w-full grid-cols-5 gap-2 sm:grid-cols-8 md:grid-cols-10">
                    {visibleChapters.map((item) => item.kind === "chapter" && (
                      <ChapterButton key={item.entry.chapter_key} path={initial && chapterPath(initial.toc.document, item.entry)} onOpen={() => openChapter(item.entry.chapter_key)} aria-label={`${documentInfo.title} chapter ${bibleChapterLabel(item.entry)}`} className={`flex aspect-square w-full items-center justify-center rounded-md border border-brand-muted/25 bg-brand-bg text-sm font-medium text-brand-primary ${LIFT}`}>
                        {bibleChapterLabel(item.entry)}
                      </ChapterButton>
                    ))}
                  </div>
                ) : (
                  <div className="grid min-w-0 gap-2 sm:grid-cols-2">
                    {visibleChapters.map((item) => item.kind === "held" ? <HeldCell key={item.held.key} held={item.held} /> : (
                      <ChapterButton key={item.entry.chapter_key} path={initial && chapterPath(initial.toc.document, item.entry)} onOpen={() => openChapter(item.entry.chapter_key)} className={`flex min-h-12 min-w-0 items-start gap-3 rounded-md border border-brand-muted/20 bg-brand-surface px-3 py-3 text-left ${LIFT}`}>
                        <span className="shrink-0 text-xs font-medium text-brand-accent">{item.ordinal}</span>
                        <span className="min-w-0 text-sm leading-snug text-brand-primary">{item.entry.chapter_label}</span>
                      </ChapterButton>
                    ))}
                  </div>
                )}
                {visibleChapters.length < matchingChapters.length && (
                  <div className="mt-4 flex flex-col items-center gap-2">
                    <p className="text-xs text-brand-muted">Showing {visibleChapters.length.toLocaleString()} of {matchingChapters.length.toLocaleString()} {entryPlural}</p>
                    <button type="button" onClick={() => setVisibleLimit((limit) => limit + SECTION_BATCH_SIZE)} className="min-h-11 rounded-md border border-brand-accent px-4 text-sm font-medium text-brand-accent transition-colors hover:bg-brand-accent hover:text-brand-bg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent">
                      Show more {entryPlural}
                    </button>
                  </div>
                )}
              </>
            )}
          </section>
          )}
        </main>
      </div>
    </div>
  );
}

/** A chapter in the overview: a button that switches view in place, or on a public page a
 *  link to the chapter's own address. */
function ChapterButton({ path, onOpen, ...props }: {
  path?: string;
  onOpen: () => void;
  className: string;
  children: ReactNode;
  "aria-label"?: string;
}) {
  return path ? <Link href={path} prefetch={false} {...props} /> : <button type="button" onClick={onOpen} {...props} />;
}

/** The works inside a document (D6), each with its own attribution. */
function WorksList({ works }: { works: WorkInfo[] }) {
  return (
    <div className="mt-4">
      <h2 className="text-xs font-semibold uppercase tracking-[0.08em] text-brand-muted">Works in this volume</h2>
      <ul className="mt-2 space-y-1.5 text-sm">
        {works.map((work) => {
          const label = [
            formatAttribution(work.author, { certainty: work.certainty }, null, { certainty: false }),
            formatDate({ date_display: work.date_display, year: work.year }),
          ].filter(Boolean).join(" · ");
          const tag = certaintyTag(work.certainty);
          const notes = factNotes({ attribution_note: work.attribution_note, notes: work.notes });
          return (
            <li key={work.work_key}>
              <span className="text-brand-primary">{work.title}</span>
              {label && <span className="ml-2 text-xs text-brand-muted">{label}</span>}
              {tag && <CertaintyTag tag={tag} />}
              {notes.map((note) => <p key={note} className="text-xs leading-snug text-brand-muted">{note}</p>)}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
