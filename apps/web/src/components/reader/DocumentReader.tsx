"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useAppContext } from "@/components/layout/AppContext";
import {
  putReadingProgress,
  type DocumentInfo,
  type ReaderChapter,
  type HeldText,
  type TocEntry,
  ReaderMovedError,
  ReaderRemovedError,
  ReaderRestrictedError,
} from "@/lib/api";
import type { Redirect, Tombstone } from "@/lib/corpus-lifecycle";
import {
  invalidateReaderDocument,
  isChapterCached,
  isNotFoundError,
  loadChapter as loadCachedChapter,
  loadEntryChapter,
  loadToc,
  prefetchChapter,
  type ReaderAccess,
} from "@/lib/reader-cache";
import { ChapterSection } from "./ChapterSection";
import { ReaderChrome, type ReaderFontSize, type ReaderSpacing } from "./ReaderChrome";
import { saveFeedbackContext } from "@/lib/feedbackContext";
import { ChapterTextSkeleton, ReaderChapterSkeleton, ReaderOverviewSkeleton, ReaderPageSkeleton } from "@/components/common/PageSkeletons";
import { DocumentOverview } from "./DocumentOverview";
import { isReaderReturnKey, movedReaderHref, parseReaderOrigin, READER_BACK_TARGET, readerHref } from "@/lib/readerNavigation";
import { NavPendingBar } from "@/components/common/NavPending";
import { useReaderBack } from "./useReaderBack";
import { getGuestSessionToken } from "@/lib/trial";
import { bookPath, chapterPath } from "@/lib/public-library/address";
import { whenIdle } from "@/lib/whenIdle";
import { ReaderMobileStatusHeader } from "./ReaderMobileStatusHeader";
import { ReaderRestrictedNotice } from "./ReaderRestrictedNotice";
import { ReaderRemovedNotice } from "./ReaderRemovedNotice";


function saveDataRequested(): boolean {
  return (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData === true;
}

interface ProgressWriter {
  token: string;
  docId: string;
  inFlight: boolean;
  queued: string | null;
  failed: string | null;
}

/** A public page (`/library`): the chapter the server already read, so the page arrives
 *  with its text. The contents, which can be longer than the chapter, load as they do for
 *  the rest of the reader. */
export interface PublicReader {
  chapter: ReaderChapter;
  /** The chapters just before and after this one, whose addresses need their labels. */
  neighbours: TocEntry[];
  place: { index: number; total: number };
  heldTexts: HeldText[];
}

/** Told of each chapter the reader comes to, with the contents once they are loaded. */
export type OnPublicChapter = (chapter: TocEntry, contents: TocEntry[] | null) => void;

function Inner({ docId, isGuest = false, initial, onPublicChapter }: { docId: string; isGuest?: boolean; initial?: PublicReader; onPublicChapter?: OnPublicChapter }) {
  const { token } = useAppContext();
  const [guestToken, setGuestToken] = useState("");
  const params = useSearchParams();
  // Read through a ref: the load effect must not re-run when the router object does.
  const router = useRouter();
  const routerRef = useRef(router);
  const guideBackParam = params.get("guideBack") === "1";
  const previewParam = params.get("preview") === "1";
  const initialAnchor = params.get("anchor");
  const initialChapter = initial?.chapter.chapter_key ?? params.get("chapter");
  const originParam = params.get("from");
  const origin = parseReaderOrigin(originParam);
  const question = params.get("question");
  const returnKey = params.get("returnKey");
  const [showBackGuide, setShowBackGuide] = useState(isGuest && params.get("guideBack") === "1");
  const backLabel = `Back to ${READER_BACK_TARGET[origin]}`;

  const [doc, setDoc] = useState<DocumentInfo | null>(initial?.chapter.document ?? null);
  const [toc, setToc] = useState<TocEntry[] | null>(null);
  const [heldTexts, setHeldTexts] = useState<HeldText[]>(initial?.heldTexts ?? []);
  const [tocDocument, setTocDocument] = useState<DocumentInfo | null>(null);
  const [tocFailed, setTocFailed] = useState(false);
  const [chapters, setChapters] = useState<ReaderChapter[]>(initial ? [initial.chapter] : []);
  const [currentKey, setCurrentKey] = useState<string | null>(initial?.chapter.chapter_key ?? null);
  const [highlight, setHighlight] = useState<string | null>(initialAnchor);
  const [loading, setLoading] = useState(!initial);
  const [error, setError] = useState<string | null>(null);
  // Set when the API refuses an excerpt-only document (issue #265).
  const [restricted, setRestricted] = useState<{ sourceUrl: string | null } | null>(null);
  // Set when the API answers 410: the document or passage was removed (2.4a).
  const [removed, setRemoved] = useState<Tombstone | null>(null);
  const [initialRetryKey, setInitialRetryKey] = useState(0);
  const [chapterLoading, setChapterLoading] = useState<"append" | "replace" | null>(null);
  const [chapterError, setChapterError] = useState<{ key: string; mode: "append" | "replace" } | null>(null);
  const [progressError, setProgressError] = useState(false);
  const [initialResolved, setInitialResolved] = useState(Boolean(initial));
  const [resolvedDocId, setResolvedDocId] = useState<string | null>(initial ? docId : null);
  const [fontSize, setFontSize] = useState<ReaderFontSize>("medium");
  const [spacing, setSpacing] = useState<ReaderSpacing>("comfortable");
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const requestedRef = useRef<Set<string>>(new Set(initial ? [initial.chapter.chapter_key] : []));
  const pendingAppendsRef = useRef<Map<string, number>>(new Map());
  const chapterRequestRef = useRef(0);
  const replacePendingRef = useRef(false);
  const progressWriterRef = useRef<ProgressWriter | null>(null);
  const tocControllerRef = useRef<AbortController | null>(null);
  const tocRevalidatedRef = useRef(false);
  const tocShownRef = useRef(false);
  // Requests read the token through a ref so a routine token refresh does not
  // re-run the load effect, which would drop appended chapters and return the
  // reader to the chapter it was opened at.
  const tokenRef = useRef(token);
  const canRead = Boolean(token) || Boolean(guestToken);

  useEffect(() => { tokenRef.current = token; }, [token]);
  useEffect(() => { routerRef.current = router; }, [router]);
  useEffect(() => { if (isGuest) queueMicrotask(() => setGuestToken(getGuestSessionToken())); }, [isGuest]);

  // Opens where a moved document or passage went, in place of this URL (2.4a).
  const moveTo = useCallback((redirect: Pick<Redirect, "document_id" | "anchor" | "chapter_key">) => {
    routerRef.current.replace(movedReaderHref(redirect, { origin, question, returnKey, isGuest, guideBack: guideBackParam, preview: previewParam }));
  }, [guideBackParam, isGuest, origin, previewParam, question, returnKey]);

  const readerAccess = useCallback((): ReaderAccess => ({
    token: tokenRef.current,
    guestToken: guestToken || undefined,
  }), [guestToken]);

  // The table of contents only feeds the chrome (position, Previous/Next), so it
  // loads beside the chapter and never holds it back. A background refresh keeps
  // whatever contents are already showing if it fails; with none showing yet, a
  // failure must still surface so the chrome can offer a retry.
  const requestToc = useCallback((refresh = false) => {
    const background = refresh && tocShownRef.current;
    tocControllerRef.current?.abort();
    const controller = new AbortController();
    tocControllerRef.current = controller;
    if (!background) setTocFailed(false);
    loadToc(readerAccess(), docId, controller.signal).then((response) => {
      if (tocControllerRef.current !== controller) return;
      tocShownRef.current = true;
      setTocDocument(response.document);
      setToc(response.chapters);
      // A public page names the texts left out without linking to them.
      if (!initial) setHeldTexts(response.held_texts ?? []);
      setTocFailed(false);
    }, () => {
      if (tocControllerRef.current !== controller || background) return;
      setTocFailed(true);
    });
  }, [docId, initial, readerAccess]);

  useEffect(() => {
    if (!initial || !guestToken) return;
    requestToc();
    return () => { tocControllerRef.current?.abort(); };
  }, [guestToken, initial, requestToc]);

  // A public page's address and title follow the reader from chapter to chapter. A chapter
  // already read but not in the contents (they load separately) is told by its own label.
  useEffect(() => {
    if (!onPublicChapter || !currentKey) return;
    const chapter = toc?.find((entry) => entry.chapter_key === currentKey)
      ?? chapters.find((entry) => entry.chapter_key === currentKey);
    if (chapter) onPublicChapter({ chapter_key: chapter.chapter_key, chapter_label: chapter.chapter_label }, toc);
  }, [chapters, currentKey, onPublicChapter, toc]);

  useEffect(() => {
    try {
      const storedFont = localStorage.getItem("theocorpus-reader-font");
      const storedSpacing = localStorage.getItem("theocorpus-reader-spacing");
      // eslint-disable-next-line react-hooks/set-state-in-effect -- localStorage can only be read after hydration
      if (storedFont === "small" || storedFont === "medium" || storedFont === "large") setFontSize(storedFont);
      if (storedSpacing === "compact" || storedSpacing === "comfortable" || storedSpacing === "relaxed") setSpacing(storedSpacing);
    } catch {}
  }, []);

  function changeFontSize(value: ReaderFontSize) {
    setFontSize(value);
    try { localStorage.setItem("theocorpus-reader-font", value); } catch {}
  }

  function changeSpacing(value: ReaderSpacing) {
    setSpacing(value);
    try { localStorage.setItem("theocorpus-reader-spacing", value); } catch {}
  }

  useEffect(() => {
    if (!canRead || initial) return;
    const controller = new AbortController();
    let alive = true;
    const access = readerAccess();
    chapterRequestRef.current += 1;
    replacePendingRef.current = false;
    tocRevalidatedRef.current = false;
    tocShownRef.current = false;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- opening another document clears the last one before it loads
    setInitialResolved(false);
    setResolvedDocId(null);
    setError(null);
    setRestricted(null);
    setRemoved(null);
    setLoading(true);
    setDoc(null);
    setToc(null);
    setHeldTexts([]);
    setTocDocument(null);
    setChapters([]);
    setCurrentKey(null);
    pendingAppendsRef.current.clear();
    setHighlight(initialAnchor);
    requestToc();
    (async () => {
      try {
        // ReaderEntry shows the overview unless the URL names an anchor or a
        // chapter, so one of the two is always present here. Resuming at saved
        // progress is the overview's "Continue at" action, not this path's.
        let chapter: ReaderChapter;
        try {
          chapter = initialAnchor
            ? await loadEntryChapter(access, docId, { anchor: initialAnchor, signal: controller.signal })
            : await loadCachedChapter(access, docId, initialChapter!, controller.signal);
        } catch (caught) {
          if (isNotFoundError(caught)) invalidateReaderDocument(access, docId);
          throw caught;
        }
        if (!alive) return;
        // The API followed a redirect into another document: put that document in
        // the URL, so the chapters loaded from here on come from it.
        if (chapter.redirected_from && chapter.document.id !== docId) {
          moveTo({ document_id: chapter.document.id, anchor: chapter.highlight_anchor, chapter_key: chapter.chapter_key });
          return;
        }
        if (chapter.redirected_from) setHighlight(chapter.highlight_anchor);
        setDoc(chapter.document);
        setChapters([chapter]);
        setCurrentKey(chapter.chapter_key);
        requestedRef.current = new Set([chapter.chapter_key]);
        setInitialResolved(true);
        setResolvedDocId(docId);
      } catch (caught) {
        if (!alive || (caught as DOMException).name === "AbortError") return;
        if (caught instanceof ReaderRestrictedError) setRestricted({ sourceUrl: caught.sourceUrl });
        else if (caught instanceof ReaderRemovedError) setRemoved(caught.tombstone);
        else if (caught instanceof ReaderMovedError) {
          moveTo(caught.redirect);
          return;
        } else setError("Failed to load");
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
      controller.abort();
      tocControllerRef.current?.abort();
      tocControllerRef.current = null;
      chapterRequestRef.current += 1;
      replacePendingRef.current = false;
    };
  }, [canRead, docId, initial, initialAnchor, initialChapter, initialRetryKey, isGuest, moveTo, readerAccess, requestToc]);

  // Both responses carry the document's passage count. If they disagree, the
  // corpus was republished while one of them sat in the cache. Either could be
  // the stale one, so drop all of the document's cached data and fetch the
  // contents again, once per open; a stale chapter already on screen stays until
  // the reader moves, and that load then comes from the server.
  useEffect(() => {
    // In the commit that switches documents, chapters still belong to the old one.
    if (!tocDocument || tocRevalidatedRef.current || resolvedDocId !== docId) return;
    if (chapters.every((item) => item.document.chunk_count === tocDocument.chunk_count)) return;
    tocRevalidatedRef.current = true;
    invalidateReaderDocument(readerAccess(), docId);
    requestToc(true);
  }, [chapters, docId, readerAccess, requestToc, resolvedDocId, tocDocument]);

  // Warm the chapter after the last one shown, so Next and scrolling on are
  // served from memory. Moving elsewhere cancels a prefetch still in flight,
  // without affecting a load that has already joined it.
  useEffect(() => {
    // In the commit that switches documents, chapters still belong to the old one.
    const nextKey = resolvedDocId === docId ? chapters[chapters.length - 1]?.next_chapter_key : null;
    if (!nextKey || chapters.some((item) => item.chapter_key === nextKey)) return;
    const access = readerAccess();
    if (!access.token && !access.guestToken) return;
    if (isChapterCached(access, docId, nextKey) || saveDataRequested()) return;
    const controller = new AbortController();
    const cancel = whenIdle(() => prefetchChapter(access, docId, nextKey, controller.signal), 2000, 200);
    return () => {
      cancel();
      controller.abort();
    };
  }, [chapters, docId, readerAccess, resolvedDocId]);

  useEffect(() => {
    progressWriterRef.current = token && !isGuest
      ? { token, docId, inFlight: false, queued: null, failed: null }
      : null;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- a new writer starts without the last one's failure
    setProgressError(false);
  }, [docId, isGuest, token]);

  const drainProgress = useCallback(async (writer: ProgressWriter) => {
    if (writer.inFlight) return;
    writer.inFlight = true;
    try {
      while (writer.queued) {
        const chapterKey = writer.queued;
        writer.queued = null;
        try {
          await putReadingProgress(writer.token, writer.docId, chapterKey);
        } catch {
          // If the user moved again while this save was in flight, discard the
          // older failed location and try the already-coalesced latest one.
          if (writer.queued) continue;
          writer.failed = chapterKey;
          if (progressWriterRef.current === writer) setProgressError(true);
          break;
        }
      }
    } finally {
      writer.inFlight = false;
      if (writer.queued && !writer.failed) void drainProgress(writer);
    }
  }, []);

  useEffect(() => {
    if (!initialResolved || resolvedDocId !== docId || !currentKey) return;
    const writer = progressWriterRef.current;
    if (!writer || writer.docId !== docId || writer.token !== token) return;
    writer.queued = currentKey;
    writer.failed = null;
    setProgressError(false);
    void drainProgress(writer);
  }, [currentKey, docId, drainProgress, initialResolved, resolvedDocId, token]);

  const retryProgress = useCallback(() => {
    const writer = progressWriterRef.current;
    if (!writer?.failed) return;
    writer.queued = writer.failed;
    writer.failed = null;
    setProgressError(false);
    void drainProgress(writer);
  }, [drainProgress]);

  useEffect(() => {
    if (highlight && chapters.length === 1) {
      document.getElementById(`anchor-${highlight}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [chapters, highlight]);

  const loadChapter = useCallback(async (key: string, mode: "append" | "replace") => {
    const access = readerAccess();
    if (!access.token && !access.guestToken) return;
    if (mode === "append" && replacePendingRef.current) return;
    if (mode === "append" && (requestedRef.current.has(key) || pendingAppendsRef.current.has(key))) return;
    const requestId = ++chapterRequestRef.current;
    if (mode === "replace") replacePendingRef.current = true;
    else pendingAppendsRef.current.set(key, requestId);
    // A chapter already in memory swaps in without flashing the loading skeleton.
    setChapterLoading(isChapterCached(access, docId, key) ? null : mode);
    setChapterError(null);
    try {
      const loaded = await loadCachedChapter(access, docId, key);
      // No outside link on a public page, as in the chapter it arrived with.
      const chapter = initial ? { ...loaded, passages: loaded.passages.map((p) => ({ ...p, official_latin_url: null })) } : loaded;
      if (requestId !== chapterRequestRef.current) return;
      // The chapter moved into another document since the contents were loaded.
      if (chapter.redirected_from && chapter.document.id !== docId) {
        moveTo({ document_id: chapter.document.id, anchor: chapter.highlight_anchor, chapter_key: chapter.chapter_key });
        return;
      }
      setChapters((previous) => {
        if (mode === "replace") return [chapter];
        if (previous.some((item) => item.chapter_key === key)) return previous;
        return [...previous, chapter];
      });
      if (mode === "append") requestedRef.current.add(chapter.chapter_key);
      if (mode === "replace") {
        requestedRef.current = new Set([chapter.chapter_key]);
        setCurrentKey(chapter.chapter_key);
        setHighlight(null);
        scrollRef.current?.scrollTo({ top: 0 });
      }
    } catch (caught) {
      if (requestId === chapterRequestRef.current) {
        if (caught instanceof ReaderRemovedError) { setRemoved(caught.tombstone); return; }
        if (caught instanceof ReaderMovedError) { moveTo(caught.redirect); return; }
      }
      // A missing chapter usually means the contents in memory predate a
      // republish; refresh them so the reader can navigate by current keys.
      if (isNotFoundError(caught)) invalidateReaderDocument(access, docId);
      if (requestId !== chapterRequestRef.current) return;
      if (isNotFoundError(caught)) requestToc(true);
      setChapterError({ key, mode });
    } finally {
      if (mode === "append" && pendingAppendsRef.current.get(key) === requestId) {
        pendingAppendsRef.current.delete(key);
      }
      if (requestId === chapterRequestRef.current) {
        replacePendingRef.current = false;
        setChapterLoading(null);
      }
    }
  }, [docId, initial, moveTo, readerAccess, requestToc]);

  const jump = useCallback((key: string) => {
    void loadChapter(key, "replace");
  }, [loadChapter]);

  function onScroll(event: React.UIEvent<HTMLDivElement>) {
    const element = event.currentTarget;
    if (!replacePendingRef.current && element.scrollHeight - element.scrollTop - element.clientHeight < 600) {
      const last = chapters[chapters.length - 1];
      // A chapter that failed to append waits for its Retry button, not the next scroll.
      const failed = chapterError?.mode === "append" && chapterError.key === last?.next_chapter_key;
      if (last?.next_chapter_key && !failed && !chapters.some((chapter) => chapter.chapter_key === last.next_chapter_key)) {
        void loadChapter(last.next_chapter_key, "append");
      }
    }
    const containerTop = element.getBoundingClientRect().top;
    let visibleKey = currentKey;
    element.querySelectorAll("section[data-chapter-key]").forEach((section) => {
      if (section.getBoundingClientRect().top - containerTop <= 80) visibleKey = section.getAttribute("data-chapter-key");
    });
    if (visibleKey && visibleKey !== currentKey) setCurrentKey(visibleKey);
  }

  const back = useReaderBack({ isGuest, origin, question, returnKey, preview: params.get("preview") === "1" });
  function goBack() {
    setShowBackGuide(false);
    back.goBack();
  }

  function browseSections() {
    if (initial) {
      router.push(bookPath(initial.chapter.document));
      return;
    }
    // Overview and chapter are one route that differs only in its search params,
    // so switch with the History API: Next syncs useSearchParams without a
    // server round trip, which router.replace would make.
    window.history.replaceState(null, "", readerHref({
      docId,
      origin,
      question,
      returnKey: isReaderReturnKey(returnKey) ? returnKey : null,
      guest: isGuest,
      guideBack: params.get("guideBack") === "1",
      preview: params.get("preview") === "1",
    }));
  }

  function reportContent() {
    saveFeedbackContext({ category: "content", origin: "reader", route: "/reader", document_id: docId });
  }

  if (removed) {
    return (
      <ReaderRemovedNotice
        tombstone={removed}
        header={<ReaderMobileStatusHeader />}
        onBack={goBack}
        backPending={back.pending}
        isGuest={isGuest}
      />
    );
  }
  if (restricted) {
    return (
      <ReaderRestrictedNotice
        sourceUrl={restricted.sourceUrl}
        header={<ReaderMobileStatusHeader />}
        onBack={goBack}
        backPending={back.pending}
      />
    );
  }
  if (error) {
    return (
      <div className="flex h-full flex-col bg-brand-bg">
        <ReaderMobileStatusHeader />
        <div className="flex flex-1 flex-col items-center justify-center gap-4">
          <p className="text-sm text-brand-muted">This document couldn&apos;t be loaded.</p>
          <div className="flex items-center gap-4">
            <button onClick={() => setInitialRetryKey((value) => value + 1)} className="text-sm font-medium text-brand-accent hover:underline">Try again</button>
            <button onClick={goBack} aria-busy={back.pending || undefined} className="relative text-sm text-brand-muted hover:text-brand-accent">← Back<NavPendingBar pending={back.pending} /></button>
          </div>
        </div>
      </div>
    );
  }
  if (loading && !doc) {
    return <ReaderPageSkeleton />;
  }
  if (!doc) return <ReaderMobileStatusHeader />;

  const currentChapter = chapters.find((item) => item.chapter_key === currentKey) ?? null;
  const fontPixels = fontSize === "small" ? "14px" : fontSize === "large" ? "18px" : "16px";
  const lineHeight = spacing === "compact" ? "1.55" : spacing === "relaxed" ? "2.1" : "1.8";

  const failedChapter = chapterError && (
    <div className="px-6 py-6 text-center">
      <p className="mb-2 text-sm text-brand-muted">Chapter couldn&apos;t be loaded.</p>
      <button className="text-sm text-brand-accent hover:underline" onClick={() => void loadChapter(chapterError.key, chapterError.mode)}>Retry</button>
    </div>
  );

  return (
    <div className="flex h-full flex-col bg-brand-bg">
      <ReaderChrome
        document={doc}
        toc={toc ?? []}
        tocStatus={toc ? "ready" : tocFailed ? "error" : "loading"}
        onRetryToc={() => requestToc()}
        currentChapter={currentChapter}
        currentChapterKey={currentKey}
        place={currentKey === initial?.chapter.chapter_key ? initial?.place : null}
        links={initial && {
          book: bookPath(initial.chapter.document),
          chapter: (key) => chapterPath(initial.chapter.document, {
            chapter_key: key,
            // Without its label, the address still redirects to the one with it.
            chapter_label: (toc ?? initial.neighbours).find((entry) => entry.chapter_key === key)?.chapter_label ?? "",
          }),
        }}
        backLabel={backLabel}
        onBack={goBack}
        backPending={back.pending}
        onBrowseSections={browseSections}
        onJump={jump}
        fontSize={fontSize}
        spacing={spacing}
        onFontSizeChange={changeFontSize}
        onSpacingChange={changeSpacing}
        onReportContent={reportContent}
        reportHref={isGuest ? "/guest/feedback" : "/feedback"}
        showBackGuide={showBackGuide}
        onDismissBackGuide={() => setShowBackGuide(false)}
      />
      <div className="relative flex min-h-0 flex-1 flex-col">
      {/* Over the chapter being left, which keeps its place should the next one not come. */}
      {chapterLoading === "replace" && (
        <div className="shown-late absolute inset-0 z-[5] flex flex-col bg-brand-bg" role="status" aria-label="Loading chapter"><ChapterTextSkeleton /></div>
      )}
      <div
        ref={scrollRef}
        inert={chapterLoading === "replace" || undefined}
        onScroll={onScroll}
        className="reader-content flex-1 overflow-y-auto"
        style={{ "--reader-font-size": fontPixels, "--reader-line-height": lineHeight } as React.CSSProperties}
      >
        {chapters.map((chapter) => (
          <ChapterSection
            key={chapter.chapter_key}
            chapter={chapter}
            highlightAnchor={highlight}
            heldTexts={heldTexts}
            first={toc ? toc[0]?.chapter_key === chapter.chapter_key : initial?.place.index === 0 && initial.chapter.chapter_key === chapter.chapter_key}
          />
        ))}
        {chapterLoading === "append" && (
          <div className="animate-pulse space-y-3 px-6 py-8" aria-label="Loading chapter">
            <div className="h-4 w-2/3 rounded bg-brand-surface" />
            <div className="h-4 w-full rounded bg-brand-surface" />
            <div className="h-4 w-5/6 rounded bg-brand-surface" />
          </div>
        )}
        {chapterError?.mode === "append" && failedChapter}
        {/* One above the other, so that neither covers the other's button. */}
        {(progressError || chapterError?.mode === "replace") && (
          <div className="sticky bottom-0">
            {progressError && (
              <div role="status" className="mx-auto mb-3 flex w-fit items-center gap-3 rounded-md border border-brand-muted/30 bg-brand-surface px-3 py-2 text-xs text-brand-muted shadow-lg">
                <span>We couldn&apos;t save your reading place yet.</span>
                <button type="button" onClick={retryProgress} className="font-medium text-brand-accent hover:underline">Retry</button>
              </div>
            )}
            {chapterError?.mode === "replace" && <div className="border-t border-brand-surface bg-brand-bg">{failedChapter}</div>}
          </div>
        )}
      </div>
      </div>
    </div>
  );
}

export function DocumentReader({ docId, isGuest = false, initialMode = "overview" }: { docId: string; isGuest?: boolean; initialMode?: "overview" | "chapter" }) {
  const fallback = initialMode === "chapter" ? <ReaderChapterSkeleton /> : <ReaderOverviewSkeleton />;
  return <Suspense fallback={fallback}><ReaderEntry docId={docId} isGuest={isGuest} /></Suspense>;
}

/** The reader on a public page. No Suspense: its text must be in the page as it arrives. */
export function PublicDocumentReader({ initial, onChapter }: { initial: PublicReader; onChapter: OnPublicChapter }) {
  return <Inner docId={initial.chapter.document.id} isGuest initial={initial} onPublicChapter={onChapter} />;
}

function ReaderEntry({ docId, isGuest }: { docId: string; isGuest: boolean }) {
  const params = useSearchParams();
  if (!params.get("anchor") && !params.get("chapter")) {
    return <DocumentOverview docId={docId} mobileHeader={<ReaderMobileStatusHeader />} isGuest={isGuest} />;
  }
  return <Inner docId={docId} isGuest={isGuest} />;
}
