"use client";

import { useCallback, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { ExternalLink, Search, X } from "lucide-react";
import { useAppContext } from "@/components/layout/AppShell";
import { useGuestGate } from "@/components/layout/guestGate";
import { readGuestSearch } from "@/lib/search-experience/useSearchPageExperience";
import { LibrarySkeleton } from "@/components/common/PageSkeletons";
import { listReadingProgress, type ReadingProgress, type SourceDocument } from "@/lib/api";
import { canonicalDocuments, COLLECTIONS, getCollectionMeta } from "@/lib/collections";
import { readerHref } from "@/lib/readerNavigation";
import { useReaderReturnKey } from "@/lib/useReaderReturnKey";
import { IntentLink } from "@/components/common";
import { LIFT } from "@/lib/lift";
import { excerptSourceUrl, isExcerptOnly } from "@/lib/reader-access";
import { OverviewNotes } from "@/components/common/PassageFacts";
import { parseOverviewNotes } from "@/lib/card-notes";
import { certaintyTag, formatAttribution, formatDate, formatTranslation } from "@/lib/attribution";
import { heldCountLabel } from "@/lib/held-texts";
import { buildLibraryIndex, searchLibrary } from "@/lib/library-search";
import { useLibrarySearchAnalytics } from "@/lib/useLibrarySearchAnalytics";

// Continue Reading lists the most recent reading places the API returns, the first
// two until the person asks for the rest.
const PROGRESS_LIMIT = 6;
const PROGRESS_COLLAPSED = 2;

// The Library's search and collection, kept for the tab so they are still there on
// returning from a document.
// The guest Library keeps its own, so signing out never shows the account's search.
const searchStateKey = (isGuest: boolean) => isGuest ? "theocorpus-guest-library-search" : "theocorpus-library-search";

function readSearchState(isGuest: boolean): { query: string; collection: string } | null {
  if (typeof window === "undefined") return null;
  try {
    const parsed: unknown = JSON.parse(sessionStorage.getItem(searchStateKey(isGuest)) ?? "null");
    if (!parsed || typeof parsed !== "object") return null;
    const { query, collection } = parsed as Record<string, unknown>;
    return typeof query === "string" && typeof collection === "string" ? { query, collection } : null;
  } catch {
    return null;
  }
}

/** How the Library's rows link to the reader: one href per document, one same-tab hook. */
interface DocOpener {
  href: (docId: string) => string;
  onNavigate: () => void;
  /** For a guest: the documents they cannot open yet, which ask them to sign up instead. */
  locked?: (docId: string) => boolean;
  onLocked?: () => void;
}

// Opens a document: in the reader, or, for an excerpt-only document (issue #265), at
// its official source in a new tab. An excerpt-only document with no known source is
// listed without a link.
function DocLink({ doc, opener, className, children }: {
  doc: SourceDocument;
  opener: DocOpener;
  className: string;
  children: ReactNode;
}) {
  if (isExcerptOnly(doc)) {
    const url = excerptSourceUrl(doc);
    if (!url) return <div className={className}>{children}</div>;
    return (
      <a href={url} target="_blank" rel="noopener noreferrer" className={className}
         title="The full text isn't available on TheoCorpus. Read it at the source.">
        {children}
      </a>
    );
  }
  if (opener.locked?.(doc.id)) {
    return (
      <button type="button" onClick={opener.onLocked} className={`${className} w-full text-left`}>
        {children}
      </button>
    );
  }
  return (
    <IntentLink href={opener.href(doc.id)} onNavigate={opener.onNavigate} className={className}>
      {children}
    </IntentLink>
  );
}

function SourceMark({ doc }: { doc: SourceDocument }) {
  if (!excerptSourceUrl(doc)) return null;
  return (
    <>
      <ExternalLink size={11} aria-hidden="true" className="inline align-baseline ml-1" />
      <span className="sr-only">(opens the source in a new tab)</span>
    </>
  );
}

/** "· 17 texts read online": texts of the document held back and read online instead
 *  (corpus cleanup 4.3). The row still opens the reader, where they are listed. */
function HeldCount({ doc }: { doc: SourceDocument }) {
  const count = doc.held_count ?? 0;
  if (count <= 0) return null;
  return <span className="text-brand-muted text-xs ml-1 whitespace-nowrap" data-testid="held-count">· {heldCountLabel(count)}</span>;
}

// Canonical Catholic ordering of the 73 books, used to sort the Bible book grid
// (the /v1/sources API returns books alphabetically since they carry no year).
// A book with two names lists both at one rank: 1.4a renames "Song of Solomon" to
// "Song of Songs" at the Phase 4 publish, and either may be live (C-24).
const BOOK_ORDER: (string | string[])[] = [
  "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy",
  "Joshua", "Judges", "Ruth", "1 Samuel", "2 Samuel", "1 Kings", "2 Kings",
  "1 Chronicles", "2 Chronicles", "Ezra", "Nehemiah", "Tobit", "Judith",
  "Esther", "1 Maccabees", "2 Maccabees",
  "Job", "Psalms", "Proverbs", "Ecclesiastes", ["Song of Songs", "Song of Solomon"], "Wisdom", "Sirach",
  "Isaiah", "Jeremiah", "Lamentations", "Baruch", "Ezekiel", "Daniel",
  "Hosea", "Joel", "Amos", "Obadiah", "Jonah", "Micah", "Nahum", "Habakkuk",
  "Zephaniah", "Haggai", "Zechariah", "Malachi",
  "Matthew", "Mark", "Luke", "John", "Acts", "Romans",
  "1 Corinthians", "2 Corinthians", "Galatians", "Ephesians", "Philippians",
  "Colossians", "1 Thessalonians", "2 Thessalonians", "1 Timothy", "2 Timothy",
  "Titus", "Philemon", "Hebrews", "James", "1 Peter", "2 Peter",
  "1 John", "2 John", "3 John", "Jude", "Revelation",
];
const BOOK_RANK: Record<string, number> = Object.fromEntries(
  BOOK_ORDER.flatMap((names, i) => (Array.isArray(names) ? names : [names]).map((name) => [name, i])),
);
export function bookRank(title: string): number {
  return BOOK_RANK[title] ?? BOOK_ORDER.length; // unknown titles sort to the end
}

/** The documents in the order the Library lists them: the API's, with Bible books in
 *  canonical order. Library search keeps this order among equal matches. */
export function libraryOrder(docs: SourceDocument[]): SourceDocument[] {
  const bible = docs.filter((d) => d.collection === "bible").sort((a, b) => bookRank(a.title) - bookRank(b.title));
  let next = 0;
  return docs.map((d) => (d.collection === "bible" ? bible[next++] : d));
}

// A collapsible group row: a header you click to expand, revealing a grid of
// clickable child documents. Used for Bible translations → books and for the
// Second Vatican Council → its documents.
function ExpandableGroup({
  open, onToggle, title, subLabel, rightLabel, items, opener,
}: {
  open: boolean;
  onToggle: () => void;
  title: string;
  subLabel: string;
  rightLabel: string;
  items: SourceDocument[];
  opener: DocOpener;
}) {
  return (
    // The toggle raises exactly as the Library's document rows do. The item does not
    // clip its children (that would cut off the toggle's shadow), so the toggle and the
    // open panel round their own corners.
    <li className="rounded bg-brand-surface">
      <button
        onClick={onToggle}
        className={`w-full flex items-start justify-between gap-4 px-3 py-2 rounded text-left bg-brand-surface ${LIFT}`}
      >
        <div className="min-w-0">
          <span className="text-brand-primary text-sm">{title}</span>
          <span className="text-brand-muted text-xs ml-2">{subLabel}</span>
        </div>
        <span className="shrink-0 text-xs text-brand-accent whitespace-nowrap mt-0.5">
          {open ? "▾" : "▸"} {rightLabel}
        </span>
      </button>
      {open && (
        <div className="flex flex-wrap gap-1.5 rounded-b px-3 pb-3 pt-1 border-t border-brand-bg/40">
          {items.map((c) => (
            <DocLink
              key={c.id}
              doc={c}
              opener={opener}
              className="text-xs text-brand-primary bg-brand-bg/60 rounded px-2 py-1 hover:text-brand-accent transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
            >
              {c.title}<SourceMark doc={c} />
            </DocLink>
          ))}
        </div>
      )}
    </li>
  );
}

function BibleSection({ docs, opener }: { docs: SourceDocument[]; opener: DocOpener }) {
  const meta = getCollectionMeta("bible");
  const [expanded, setExpanded] = useState<string | null>(null);

  // Group by translation code
  const byTranslation = docs.reduce<Record<string, SourceDocument[]>>((acc, doc) => {
    const key = doc.translation ?? "Unknown";
    if (!acc[key]) acc[key] = [];
    acc[key].push(doc);
    return acc;
  }, {});

  const sectionPassages = docs.reduce((sum, d) => sum + d.chunk_count, 0);

  return (
    <section>
      <div className="flex items-center gap-3 mb-3 pb-2 border-b border-brand-surface">
        <span
          className="text-xs font-semibold px-2.5 py-0.5 rounded-full border"
          style={{ color: meta?.color, borderColor: meta?.color }}
        >
          {meta?.label ?? "bible"}
        </span>
        <span className="text-brand-muted text-xs">
          {Object.keys(byTranslation).length === 1 ? "1 translation" : `${Object.keys(byTranslation).length} translations`}
          {" · "}
          {sectionPassages.toLocaleString()} passages
        </span>
      </div>
      <ul className="space-y-1.5">
        {Object.entries(byTranslation).map(([code, books]) => {
          const totalPassages = books.reduce((sum, b) => sum + b.chunk_count, 0);
          const label = formatTranslation(code) ?? code;
          const orderedBooks = [...books].sort((a, b) => bookRank(a.title) - bookRank(b.title));
          return (
            <ExpandableGroup
              key={code}
              open={expanded === code}
              onToggle={() => setExpanded(expanded === code ? null : code)}
              title={label}
              subLabel={`${books.length} books · ${code}`}
              rightLabel={`${totalPassages.toLocaleString()} passages`}
              items={orderedBooks}
              opener={opener}
            />
          );
        })}
      </ul>
    </section>
  );
}

// Promulgation year for a Vatican II document (metadata.year overrides the
// document's year column when present).
function vat2Year(d: SourceDocument): number {
  const m = d.metadata?.year;
  return typeof m === "number" ? m : (d.year ?? 0);
}

function CouncilsSection({ docs, opener }: { docs: SourceDocument[]; opener: DocOpener }) {
  const meta = getCollectionMeta("councils");
  const [vat2Open, setVat2Open] = useState(false);

  // The re-ingest stores Vatican II documents with metadata.council === "Second
  // Vatican Council"; collapse them into one expandable entry.
  const vaticanIIDocs = docs.filter((d) => d.metadata?.council === "Second Vatican Council");
  const standalone = docs.filter((d) => d.metadata?.council !== "Second Vatican Council");

  // Build a unified, chronologically-sorted entry list: each standalone council
  // is a single clickable row; Vatican II is one collapsible group.
  type Entry =
    | { kind: "single"; sortYear: number; doc: SourceDocument }
    | { kind: "vatican2"; sortYear: number };

  const entries: Entry[] = standalone.map((d) => ({ kind: "single", sortYear: d.year ?? 0, doc: d }));
  if (vaticanIIDocs.length > 0) {
    const years = vaticanIIDocs.map(vat2Year).filter((y) => y > 0);
    entries.push({ kind: "vatican2", sortYear: years.length ? Math.min(...years) : 1962 });
  }
  entries.sort((a, b) => a.sortYear - b.sortYear);

  const councilCount = standalone.length + (vaticanIIDocs.length > 0 ? 1 : 0);
  const sectionPassages = docs.reduce((sum, d) => sum + d.chunk_count, 0);

  const vat2Years = vaticanIIDocs.map(vat2Year).filter((y) => y > 0);
  const vat2Range = vat2Years.length
    ? `${Math.min(...vat2Years)}–${Math.max(...vat2Years)}`
    : "";
  const vat2Passages = vaticanIIDocs.reduce((sum, d) => sum + d.chunk_count, 0);
  const vat2Sorted = [...vaticanIIDocs].sort((a, b) => vat2Year(a) - vat2Year(b));

  return (
    <section>
      <div className="flex items-center gap-3 mb-3 pb-2 border-b border-brand-surface">
        <span
          className="text-xs font-semibold px-2.5 py-0.5 rounded-full border"
          style={{ color: meta?.color, borderColor: meta?.color }}
        >
          {meta?.label ?? "councils"}
        </span>
        <span className="text-brand-muted text-xs">
          {councilCount === 1 ? "1 council" : `${councilCount} councils`}
          {" · "}
          {sectionPassages.toLocaleString()} passages
        </span>
      </div>
      <ul className="space-y-1.5">
        {entries.map((entry) => {
          if (entry.kind === "vatican2") {
            return (
              <ExpandableGroup
                key="second-vatican-council"
                open={vat2Open}
                onToggle={() => setVat2Open((v: boolean) => !v)}
                title="Second Vatican Council"
                subLabel={`${vat2Range} · ${vaticanIIDocs.length} documents`}
                rightLabel={`${vat2Passages.toLocaleString()} passages`}
                items={vat2Sorted}
                opener={opener}
              />
            );
          }
          const d = entry.doc;
          const num = d.metadata?.council_number as number | undefined;
          return (
            <li key={d.id}>
              <DocLink
                doc={d}
                opener={opener}
                className={`w-full flex items-start justify-between gap-4 px-3 py-2 rounded bg-brand-surface text-left ${LIFT}`}
              >
                <div className="min-w-0">
                  <span className="text-brand-primary text-sm">{d.title}<SourceMark doc={d} /></span>
                  <span className="text-brand-muted text-xs ml-2">
                    {num ? `#${num} · ` : ""}{d.year}
                  </span>
                  <HeldCount doc={d} />
                  <ExcerptNotes doc={d} />
                </div>
                <span className="shrink-0 text-xs text-brand-muted whitespace-nowrap mt-0.5">
                  {d.chunk_count.toLocaleString()} passages
                </span>
              </DocLink>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/**
 * An excerpt-only document's own notes on its row (4.4): its overview answers 403, so
 * the Library is where a reader finds them (the Code of Canon Law's canons not shown).
 */
function ExcerptNotes({ doc }: { doc: SourceDocument }) {
  const notes = isExcerptOnly(doc) ? parseOverviewNotes(doc.overview_notes) : null;
  return notes ? <OverviewNotes notes={notes} className="mt-1 text-xs" /> : null;
}

function DocRow({ doc, opener }: { doc: SourceDocument; opener: DocOpener }) {
  const attribution = [
    formatAttribution(doc.author, doc.facts, null, { certainty: false }),
    formatDate(doc.facts, doc.year),
  ].filter(Boolean).join(", ");
  const certainty = certaintyTag(doc.facts?.certainty);

  return (
    <li>
      <DocLink
        doc={doc}
        opener={opener}
        className={`w-full flex items-start justify-between gap-4 px-3 py-2 rounded bg-brand-surface text-left ${LIFT}`}
      >
        <div className="min-w-0">
          <span className="text-brand-primary text-sm">{doc.title}</span>
          {attribution && (
            <span className="text-brand-muted text-xs ml-2">{attribution}</span>
          )}
          {certainty && (
            <span className="ml-1.5 rounded border border-brand-muted/40 px-1 text-[10px] text-brand-muted">{certainty}</span>
          )}
          {doc.translation && (
            <span className="text-brand-muted text-xs ml-1">· {doc.translation}</span>
          )}
          <HeldCount doc={doc} />
          <ExcerptNotes doc={doc} />
        </div>
        <span className="shrink-0 text-xs text-brand-accent whitespace-nowrap mt-0.5">
          {excerptSourceUrl(doc) ? <ExternalLink size={12} aria-label="Opens the source in a new tab" /> : "›"}
        </span>
      </DocLink>
    </li>
  );
}

function GenericSection({ collectionKey, docs, opener }: { collectionKey: string; docs: SourceDocument[]; opener: DocOpener }) {
  const meta = getCollectionMeta(collectionKey);
  const sectionPassages = docs.reduce((sum, d) => sum + d.chunk_count, 0);

  return (
    <section>
      <div className="flex items-center gap-3 mb-3 pb-2 border-b border-brand-surface">
        <span
          className="text-xs font-semibold px-2.5 py-0.5 rounded-full border"
          style={{ color: meta?.color, borderColor: meta?.color }}
        >
          {meta?.label ?? collectionKey}
        </span>
        <span className="text-brand-muted text-xs">
          {docs.length === 1 ? "1 document" : `${docs.length} documents`}
          {" · "}
          {sectionPassages.toLocaleString()} passages
        </span>
      </div>
      <ul className="space-y-1.5">
        {docs.map((doc) => (
          <DocRow key={doc.id} doc={doc} opener={opener} />
        ))}
      </ul>
    </section>
  );
}

// One collection's section, as the full Library shows it. The unfiltered page and
// the Collection drop-down both render through here, so they cannot drift apart
// (issue #392).
function CollectionSection({ collectionKey, docs, opener }: { collectionKey: string; docs: SourceDocument[]; opener: DocOpener }) {
  if (collectionKey === "bible") return <BibleSection docs={docs} opener={opener} />;
  if (collectionKey === "councils") return <CouncilsSection docs={docs} opener={opener} />;
  return <GenericSection collectionKey={collectionKey} docs={docs} opener={opener} />;
}

/** The documents a guest's current results came from: the ones the guest reader opens. */
function guestDocumentIds(): Set<string> {
  const passages = readGuestSearch()?.continuity.passages ?? [];
  return new Set(passages.map((passage) => passage.source.document_id));
}

export function SourcesPage({ isGuest = false }: { isGuest?: boolean } = {}) {
  const {
    token, sources: storedSources, sourcesLoading, sourcesReady, sourcesError, reloadSources,
  } = useAppContext();
  const guestGate = useGuestGate();
  // Read once, on the client: the guest's results don't change while the Library is open.
  const [guestDocs] = useState<Set<string>>(() => (isGuest && typeof window !== "undefined" ? guestDocumentIds() : new Set()));
  // Old stored keys read as new ones, so the papal documents form one section (5.1b.2).
  const sources = useMemo(() => canonicalDocuments(storedSources), [storedSources]);
  const loading = sourcesLoading || !sourcesReady;
  // The page renders only in the browser (its shell waits for the account), so the
  // saved search can be read while the state is created.
  const [query, setQuery] = useState(() => readSearchState(isGuest)?.query ?? "");
  const [collection, setCollection] = useState(() => {
    const saved = readSearchState(isGuest)?.collection;
    return saved && COLLECTIONS.some((c) => c.key === saved) ? saved : "all";
  });
  const searchInputRef = useRef<HTMLInputElement>(null);
  const [progress, setProgress] = useState<ReadingProgress[]>([]);
  const [progressLoading, setProgressLoading] = useState(true);
  const [progressError, setProgressError] = useState(false);
  const [progressToken, setProgressToken] = useState<string | null>(null);
  const [progressExpanded, setProgressExpanded] = useState(false);
  const progressListId = useId();
  const progressRequestRef = useRef(0);
  // One return key for the page's rows, stable between navigations, so each
  // href is the URL its prefetch warmed. The marker is written only for a
  // same-tab navigation; a new tab takes the reader's deep-link fallback.
  const { returnKey, markReturn } = useReaderReturnKey("library");
  const libraryHref = useCallback(
    (docId: string, chapter?: string) => readerHref({ docId, origin: "library", returnKey, chapter, guest: isGuest }),
    [isGuest, returnKey],
  );
  const opener = useMemo<DocOpener>(() => ({
    href: (docId) => libraryHref(docId),
    onNavigate: markReturn,
    // A guest reads only the documents their own search found; the rest ask them to sign up.
    ...(isGuest ? {
      locked: (docId: string) => !guestDocs.has(docId),
      onLocked: () => guestGate?.requestSignup("library"),
    } : {}),
  }), [guestDocs, guestGate, isGuest, libraryHref, markReturn]);

  const fetchProgress = useCallback((signal?: AbortSignal) => {
    if (!token) return Promise.resolve();
    const requestId = ++progressRequestRef.current;
    return listReadingProgress(token, PROGRESS_LIMIT, signal)
      .then((items) => {
        if (requestId !== progressRequestRef.current) return;
        setProgress(items);
        setProgressError(false);
        setProgressToken(token);
      })
      .catch((caught) => {
        if ((caught as DOMException).name === "AbortError" || requestId !== progressRequestRef.current) return;
        setProgressError(true);
        setProgressToken(token);
      })
      .finally(() => {
        if (!signal?.aborted && requestId === progressRequestRef.current) setProgressLoading(false);
      });
  }, [token]);

  useEffect(() => {
    const controller = new AbortController();
    void fetchProgress(controller.signal);
    return () => {
      controller.abort();
      progressRequestRef.current += 1;
    };
  }, [fetchProgress]);

  const retryProgress = useCallback(() => {
    setProgressLoading(true);
    setProgressError(false);
    setProgressToken(null);
    void fetchProgress();
  }, [fetchProgress]);

  const loadedProgress = progressToken === token ? progress : [];
  const progressCollapsible = loadedProgress.length > PROGRESS_COLLAPSED;
  const visibleProgress = progressExpanded ? loadedProgress : loadedProgress.slice(0, PROGRESS_COLLAPSED);
  const visibleProgressLoading = progressToken !== token || progressLoading;
  const visibleProgressError = progressToken === token && progressError;

  useEffect(() => {
    try {
      if (query || collection !== "all") sessionStorage.setItem(searchStateKey(isGuest), JSON.stringify({ query, collection }));
      else sessionStorage.removeItem(searchStateKey(isGuest));
    } catch {
      // Storage unavailable: the search still works, it just is not kept.
    }
  }, [collection, isGuest, query]);

  const searchIndex = useMemo(() => buildLibraryIndex(libraryOrder(sources)), [sources]);
  const filteredSources = useMemo(() => (
    query.trim()
      ? searchLibrary(searchIndex, query, collection)
      : sources.filter((source) => collection === "all" || source.collection === collection)
  ), [collection, query, searchIndex, sources]);
  useLibrarySearchAnalytics(query, filteredSources.length);
  const clearSearch = () => {
    setQuery("");
    searchInputRef.current?.focus();
  };
  const filteredMode = query.trim().length > 0 || collection !== "all";
  // The text search lists matching documents flat; the drop-down alone shows the
  // collection's own section.
  const listMode = query.trim().length > 0;
  const shownCollections = collection === "all" ? COLLECTIONS.map(({ key }) => key) : [collection];

  const nonBibleSources = sources.filter((s) => s.collection !== "bible");
  const totalPassages = sources.reduce((sum, s) => sum + s.chunk_count, 0);
  const totalDocuments = nonBibleSources.length + (sources.some((s) => s.collection === "bible") ? 1 : 0);

  if (loading) return <LibrarySkeleton />;

  return (
    <div className="flex flex-col h-full overflow-y-auto">
      <div className="mx-auto w-full min-w-0 max-w-3xl px-4 py-5 sm:px-6 sm:py-6">
        <h1 className="text-2xl font-semibold text-brand-primary mb-1">Library</h1>
        {!loading && !sourcesError && totalPassages > 0 && (
          <p className="text-brand-muted text-sm mb-6">
            {totalDocuments} documents · {totalPassages.toLocaleString()} total passages
          </p>
        )}
        {(loading || sourcesError || totalPassages === 0) && (
          <p className="text-brand-muted text-sm mb-6">All documents included in the search corpus.</p>
        )}
        {isGuest && (
          <p className="-mt-4 mb-6 text-sm text-brand-muted">
            Open the documents your search found, or{" "}
            <button type="button" onClick={() => guestGate?.requestSignup("feature")} className="font-medium text-brand-accent hover:underline">
              create a free account
            </button>{" "}
            to read the Library’s full-text documents.
          </p>
        )}

        {!loading && !sourcesError && totalPassages > 0 && (
          <div className="mb-7 space-y-3">
            <label className="flex items-center gap-2 rounded-md border border-brand-muted/30 bg-brand-surface px-3 focus-within:border-brand-accent">
              <Search size={17} className="shrink-0 text-brand-muted" aria-hidden="true" />
              <span className="sr-only">Search the Library</span>
              <input
                ref={searchInputRef}
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                onKeyDown={(event) => { if (event.key === "Escape" && query) { event.preventDefault(); setQuery(""); } }}
                placeholder="Search titles, authors, or collections"
                autoComplete="off"
                spellCheck={false}
                className="min-w-0 flex-1 bg-transparent py-3 text-brand-primary outline-none placeholder:text-brand-muted [&::-webkit-search-cancel-button]:hidden"
              />
              {query && (
                <button
                  type="button"
                  onClick={clearSearch}
                  aria-label="Clear search"
                  className="-mr-1 shrink-0 rounded p-1 text-brand-muted hover:text-brand-primary focus-visible:outline-2 focus-visible:outline-brand-focus"
                >
                  <X size={17} aria-hidden="true" />
                </button>
              )}
            </label>
            <label className="flex items-center gap-3 text-sm text-brand-muted">
              <span>Collection</span>
              <select value={collection} onChange={(event) => setCollection(event.target.value)} className="min-w-0 flex-1 rounded-md border border-brand-muted/30 bg-brand-surface px-3 py-2 text-brand-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent">
                <option value="all">All collections</option>
                {COLLECTIONS.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
              </select>
            </label>
          </div>
        )}

        {!loading && !sourcesError && !filteredMode && token && (visibleProgressLoading || visibleProgress.length > 0 || visibleProgressError) && (
          <section className="mb-8" aria-labelledby="continue-reading-heading">
            <div className="mb-3 flex items-center gap-2">
              <h2 id="continue-reading-heading" className="text-base font-semibold text-brand-primary">Continue Reading</h2>
            </div>
            {visibleProgressLoading ? (
              <div className="grid min-w-0 gap-2 sm:grid-cols-2">
                {[0, 1].map((item) => <div key={item} className="h-20 animate-pulse rounded-md bg-brand-surface" />)}
              </div>
            ) : visibleProgressError ? (
              <div className="rounded-md border border-brand-muted/20 bg-brand-surface p-4">
                <p className="text-sm text-brand-muted">Your recent reading places couldn&apos;t be loaded.</p>
                <button type="button" onClick={retryProgress} className="mt-2 text-sm font-medium text-brand-accent hover:underline">Retry</button>
              </div>
            ) : (
              <>
                <div id={progressListId} className="grid min-w-0 gap-2 sm:grid-cols-2">
                  {visibleProgress.map((item) => (
                    <IntentLink key={item.document_id} href={libraryHref(item.document_id, item.chapter_key)} onNavigate={markReturn} className={`block w-full min-w-0 overflow-hidden rounded-md border border-brand-muted/20 bg-brand-surface p-3 text-left ${LIFT}`}>
                      <span className="block truncate text-sm font-medium text-brand-primary">{item.document_title}</span>
                      <span className="mt-1 block truncate text-xs text-brand-muted">{item.chapter_label}</span>
                    </IntentLink>
                  ))}
                </div>
                {progressCollapsible && (
                  <button
                    type="button"
                    aria-expanded={progressExpanded}
                    aria-controls={progressListId}
                    onClick={() => setProgressExpanded((expanded) => !expanded)}
                    className="mt-2 rounded text-sm font-medium text-brand-accent hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-focus"
                  >
                    {progressExpanded ? "Show less" : "Show more"}
                  </button>
                )}
              </>
            )}
          </section>
        )}

        {!loading && sourcesError && (
          <div className="text-center py-12">
            <p className="text-brand-muted text-sm mb-4">Couldn&apos;t load the sources list. Please try again.</p>
            <button
              onClick={() => reloadSources()}
              className="px-4 py-2 rounded text-sm text-brand-accent border border-brand-accent hover:bg-brand-accent hover:text-brand-bg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
            >
              Retry
            </button>
          </div>
        )}

        {!loading && !sourcesError && totalPassages === 0 && (
          <div className="rounded-md border border-brand-muted/20 bg-brand-surface px-5 py-10 text-center">
            <p className="text-sm text-brand-primary">The Library is currently empty.</p>
            <p className="mt-2 text-sm text-brand-muted">The Library may be temporarily unavailable. Try loading it again.</p>
            <button type="button" onClick={() => reloadSources()} className="mt-4 text-sm font-medium text-brand-accent hover:underline">Try again</button>
          </div>
        )}

        {!loading && !sourcesError && filteredMode && filteredSources.length === 0 && (
          <div className="py-12 text-center">
            <p className="text-sm text-brand-muted">
              {query.trim() ? <>No documents match &ldquo;{query.trim()}&rdquo;{collection !== "all" && <> in {getCollectionMeta(collection)?.label ?? "this collection"}</>}.</> : "No Library documents match those filters."}
            </p>
            {query.trim() && <p className="mt-1 text-sm text-brand-muted">Try a title, an author&apos;s name, or fewer words.</p>}
            <button type="button" onClick={() => { setQuery(""); setCollection("all"); }} className="mt-3 text-sm text-brand-accent hover:underline">Clear filters</button>
          </div>
        )}

        {!loading && !sourcesError && listMode && filteredSources.length > 0 && (
          <section>
            <p className="mb-3 text-xs text-brand-muted">{filteredSources.length} {filteredSources.length === 1 ? "document" : "documents"}</p>
            <ul className="space-y-1.5">
              {filteredSources.map((doc) => <DocRow key={doc.id} doc={doc} opener={opener} />)}
            </ul>
          </section>
        )}

        {!loading && !sourcesError && totalPassages > 0 && !listMode && filteredSources.length > 0 && (
          <div className="space-y-8">
            {shownCollections.map((key) => {
              const docs = sources.filter((s) => s.collection === key);
              if (docs.length === 0) return null;
              return <CollectionSection key={key} collectionKey={key} docs={docs} opener={opener} />;
            })}
          </div>
        )}
      </div>
    </div>
  );
}
