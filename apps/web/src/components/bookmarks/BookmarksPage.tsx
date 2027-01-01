"use client";

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useAppContext } from "@/components/layout/AppContext";
import { LoadError } from "@/components/common/LoadError";
import { SearchField } from "@/components/common/SearchField";
import { SavedPassagesSkeleton } from "@/components/common/PageSkeletons";
import { BookmarkCard } from "./BookmarkCard";
import { getBookmarks, removeBookmark, type Bookmark } from "@/lib/api";
import { Toast, useToast } from "@/components/common";
import { normalizeForSearch } from "@/lib/contents-tree";
import { getCollectionMeta } from "@/lib/collections";
import { trackPassageUnsaved } from "@/lib/analytics";
import { useGrowingCount } from "@/lib/useGrowingCount";

// Cards drawn with the page, enough for a tall screen, and then at a time.
const CARDS = { first: 6, step: 6 };

function compareBookmarksNewest(first: Bookmark, second: Bookmark): number {
  const timestampDifference = Date.parse(second.created_at) - Date.parse(first.created_at);
  return timestampDifference || second.id.localeCompare(first.id);
}

export function BookmarksPage() {
  const { token, setBookmarkForChunk } = useAppContext();
  const [bookmarks, setBookmarks] = useState<Bookmark[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const requestRef = useRef(0);
  const { toast, showToast } = useToast();

  function fetchBookmarks() {
    if (!token) return;
    const requestId = ++requestRef.current;
    setLoading(true);
    setError(null);
    getBookmarks(token, true)
      .then((data) => {
        if (requestId !== requestRef.current) return;
        setBookmarks(data);
      })
      .catch(() => {
        if (requestId !== requestRef.current) return;
        setError("Couldn't load your saved passages. Please try again.");
      })
      .finally(() => {
        if (requestId === requestRef.current) setLoading(false);
      });
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- a new account starts with a fresh list and filter
    setQuery("");
    if (!token) {
      setBookmarks([]);
      setLoading(false);
      return;
    }
    fetchBookmarks();
    return () => {
      requestRef.current += 1;
    };
  // fetchBookmarks intentionally uses the token captured for this effect.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  // What is typed shows at once; the passages found follow as soon as they are ready.
  const shownQuery = useDeferredValue(query);
  const filteredBookmarks = useMemo(() => {
    const term = normalizeForSearch(shownQuery.trim());
    if (!term) return bookmarks;
    return bookmarks.filter((bookmark) => {
      const source = bookmark.chunk?.source;
      const collectionLabel = source ? getCollectionMeta(source.collection)?.label : null;
      return [
        bookmark.note,
        bookmark.chunk?.content,
        source?.reference,
        source?.document_title,
        source?.author,
        source?.collection,
        collectionLabel,
      ].some((value) => normalizeForSearch(value ?? "").includes(term));
    });
  }, [bookmarks, shownQuery]);
  const cardCount = useGrowingCount(bookmarks.length, CARDS);

  // Both stay the same between renders, so a card is drawn again only when it changes.
  const handleNoteUpdated = useCallback((bookmarkId: string, note: string | null) => {
    setBookmarks((prev) =>
      prev.map((b) => (b.id === bookmarkId ? { ...b, note } : b))
    );
  }, []);

  const handleRemove = useCallback(async (bookmark: Bookmark) => {
    if (!token) return;
    const mutationRequestId = requestRef.current;
    setBookmarks((prev) => prev.filter((b) => b.id !== bookmark.id));
    setBookmarkForChunk(bookmark.chunk_id, null);
    try {
      await removeBookmark(token, bookmark.id);
      // Counted once the removal is real; a rolled-back one is not.
      trackPassageUnsaved({ collection: bookmark.chunk?.source.collection ?? "", isGuest: false });
    } catch {
      if (mutationRequestId !== requestRef.current) return;
      setBookmarks((prev) => {
        if (prev.some((item) => item.id === bookmark.id)) return prev;
        return [...prev, bookmark].sort(compareBookmarksNewest);
      });
      setBookmarkForChunk(bookmark.chunk_id, bookmark.id);
      showToast("Couldn't remove passage. Restored.", "error");
    }
  }, [setBookmarkForChunk, showToast, token]);

  if (loading) return <SavedPassagesSkeleton />;

  return (
    <div className="flex flex-col h-full overflow-y-auto">
      <div className="mx-auto w-full min-w-0 max-w-3xl px-4 py-5 sm:px-6 sm:py-6">
        <h1 className="mb-5 text-2xl font-semibold text-brand-primary">Saved Passages</h1>

        {error && (
          <LoadError message={error} onRetry={fetchBookmarks} />
        )}

        {!error && bookmarks.length === 0 && (
          <div className="text-center py-16">
            <p className="text-brand-muted text-sm mb-4 max-w-sm mx-auto">
              You haven&apos;t saved any passages yet. Start exploring and save passages that speak to you.
            </p>
            <Link
              href="/search"
              className="inline-block px-4 py-2 rounded text-sm text-brand-accent border border-brand-accent hover:bg-brand-accent hover:text-brand-bg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
            >
              Start Searching
            </Link>
          </div>
        )}

        {!error && bookmarks.length > 0 && (
          <SearchField
            className="mb-5"
            label="Search saved passages"
            value={query}
            onChange={setQuery}
            placeholder="Search passages, sources, or notes"
          />
        )}

        {!error && bookmarks.length > 0 && filteredBookmarks.length === 0 && (
          <div className="py-12 text-center">
            <p className="text-sm text-brand-muted">No saved passages match that search.</p>
            <button type="button" onClick={() => setQuery("")} className="mt-3 text-sm text-brand-accent hover:underline">Clear search</button>
          </div>
        )}

        {!error && bookmarks.length > 0 && (
          <div className="space-y-3">
            {filteredBookmarks.slice(0, cardCount).map((bookmark) => (
              <BookmarkCard
                key={bookmark.id}
                bookmark={bookmark}
                token={token}
                onRemove={handleRemove}
                onNoteUpdated={handleNoteUpdated}
                showToast={showToast}
              />
            ))}
          </div>
        )}
      </div>
      {toast.visible && <Toast message={toast.message} type={toast.type} />}
    </div>
  );
}
