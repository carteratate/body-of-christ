"use client";

import Link from "next/link";
import { useIntentPrefetch } from "@/lib/useIntentPrefetch";
import { memo, useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import type { SearchSummaryV2 } from "@/lib/api";
import { trackHistoryRestored } from "@/lib/analytics";
import { questionPath } from "@/lib/questions";

const DELETE_REVEAL_PX = 88;
const SWIPE_THRESHOLD_PX = 44;

interface HistorySearchRowProps {
  search: SearchSummaryV2;
  active?: boolean;
  revealed: boolean;
  deleting?: boolean;
  showDate?: boolean;
  /** The pointer rests on, or keyboard focus reaches, the row's link. */
  onIntent?: (search: SearchSummaryV2) => void;
  onIntentEnd?: () => void;
  onReveal: (id: string) => void;
  onClose: () => void;
  onDelete: (id: string) => void;
}

/** Memoized, so that a letter typed above a long history does not draw every row again: the
 *  callbacks must stay the same between renders. */
export const HistorySearchRow = memo(function HistorySearchRow({
  search,
  active = false,
  revealed,
  deleting = false,
  showDate = false,
  onIntent,
  onIntentEnd,
  onReveal,
  onClose,
  onDelete,
}: HistorySearchRowProps) {
  // A question page's entry opens the page, which is no search to restore.
  const href = search.question_slug ? questionPath(search.question_slug) : `/search?restore=${search.id}`;
  // Rows don't prefetch on sight: a page of history is ~15 distinct URLs, each a
  // middleware run and a server render. Warm the route when the pointer or
  // keyboard focus rests on the row.
  const routeIntent = useIntentPrefetch(href, { enabled: !revealed && !deleting });
  const deleteButtonRef = useRef<HTMLButtonElement>(null);
  const revealButtonRef = useRef<HTMLButtonElement>(null);
  const dragStart = useRef<{ x: number; y: number; initialX: number } | null>(null);
  const dragCurrentX = useRef<number | null>(null);
  const dragged = useRef(false);
  const focusDeleteAfterReveal = useRef(false);
  const deletePointerArmed = useRef(false);
  const [dragX, setDragX] = useState<number | null>(null);

  const translateX = dragX ?? (revealed ? -DELETE_REVEAL_PX : 0);
  const resultLabel = search.result_count === null
    ? "Results unavailable"
    : `${search.result_count} ${search.result_count === 1 ? "result" : "results"}`;
  const createdAt = new Date(search.created_at);
  const dateLabel = createdAt.toLocaleDateString([], { dateStyle: "medium" });
  const timeLabel = createdAt.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

  useEffect(() => {
    if (revealed && focusDeleteAfterReveal.current) {
      focusDeleteAfterReveal.current = false;
      deleteButtonRef.current?.focus();
    }
  }, [revealed]);

  function handlePointerDown(event: React.PointerEvent<HTMLDivElement>) {
    if (event.pointerType === "mouse" || deleting) return;
    dragStart.current = {
      x: event.clientX,
      y: event.clientY,
      initialX: revealed ? -DELETE_REVEAL_PX : 0,
    };
    dragged.current = false;
    event.currentTarget.setPointerCapture?.(event.pointerId);
  }

  function handlePointerMove(event: React.PointerEvent<HTMLDivElement>) {
    const start = dragStart.current;
    if (!start) return;
    const deltaX = event.clientX - start.x;
    const deltaY = event.clientY - start.y;
    if (Math.abs(deltaY) > Math.abs(deltaX) && !dragged.current) return;
    if (Math.abs(deltaX) > 6) dragged.current = true;
    const nextX = Math.max(-DELETE_REVEAL_PX, Math.min(0, start.initialX + deltaX));
    dragCurrentX.current = nextX;
    setDragX(nextX);
  }

  function finishPointerGesture() {
    if (!dragStart.current) return;
    const finalX = dragCurrentX.current ?? dragStart.current.initialX;
    dragStart.current = null;
    dragCurrentX.current = null;
    setDragX(null);
    if (finalX <= -SWIPE_THRESHOLD_PX) onReveal(search.id);
    else onClose();
  }

  function cancelPointerGesture() {
    dragStart.current = null;
    dragCurrentX.current = null;
    dragged.current = false;
    setDragX(null);
  }

  function closeAndRestoreFocus() {
    onClose();
    requestAnimationFrame(() => revealButtonRef.current?.focus());
  }

  function handleLinkClick(event: React.MouseEvent<HTMLAnchorElement>) {
    if (dragged.current || revealed) {
      event.preventDefault();
      event.stopPropagation();
      dragged.current = false;
      onClose();
      return;
    }
    if (!search.question_slug) trackHistoryRestored({ surface: "history_page" });
  }

  return (
    <div
      data-history-row={search.id}
      // Hover and keyboard focus both raise the card: a darker surface, a hairline edge, a soft shadow.
      className="group relative overflow-hidden rounded-md transition-shadow duration-200 hover:shadow-lift has-[a:focus-visible]:shadow-lift"
      onContextMenu={(event) => {
        event.preventDefault();
        if (!deleting) onReveal(search.id);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape" && revealed) {
          event.preventDefault();
          closeAndRestoreFocus();
        }
      }}
    >
      <div
        className="relative z-10 flex min-w-0 items-center rounded-md bg-brand-surface text-brand-muted transition-[transform,background-color] duration-200 touch-pan-y group-hover:bg-brand-surface-hover group-has-[a:focus-visible]:bg-brand-surface-hover"
        style={{
          transform: `translateX(${translateX}px)`,
          transitionDuration: dragX === null ? undefined : "0ms",
        }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={finishPointerGesture}
        onPointerCancel={cancelPointerGesture}
      >
        <Link
          href={href}
          prefetch={false}
          onClick={handleLinkClick}
          onPointerEnter={(event) => {
            if (event.pointerType !== "mouse") return;
            routeIntent.onPointerEnter(event);
            if (!search.question_slug) onIntent?.(search);
          }}
          onPointerLeave={() => {
            routeIntent.onPointerLeave();
            onIntentEnd?.();
          }}
          // Keyboard focus only: moving focus after a delete is not the reader's intent.
          onFocus={(event) => {
            if (!event.currentTarget.matches(":focus-visible")) return;
            routeIntent.onFocus(event);
            if (!search.question_slug) onIntent?.(search);
          }}
          onBlur={() => {
            routeIntent.onBlur();
            onIntentEnd?.();
          }}
          aria-label={search.query}
          aria-current={active ? "true" : undefined}
          className="block min-w-0 flex-1 px-3 py-3 focus-visible:outline-hidden"
          title={search.query}
        >
          <span className="block truncate text-sm text-brand-primary">
            {search.query}
          </span>
          <span className="mt-1 flex items-center gap-1.5 text-xs text-brand-muted">
            {active && (
              <>
                <span className="size-1.5 shrink-0 rounded-full bg-brand-accent" aria-hidden="true" />
                <span className="text-brand-primary/80" title="Open on the search page">Current</span>
                <span aria-hidden="true">·</span>
              </>
            )}
            <span>{resultLabel} · {showDate ? `${dateLabel} · ` : ""}{timeLabel}</span>
          </span>
        </Link>
        <button
          ref={revealButtonRef}
          type="button"
          onClick={(event) => {
            event.preventDefault();
            event.stopPropagation();
            focusDeleteAfterReveal.current = event.detail === 0;
            onReveal(search.id);
          }}
          disabled={deleting}
          tabIndex={revealed ? -1 : 0}
          aria-label={`Show delete option for ${search.query}`}
          className={`mr-1 shrink-0 rounded p-2 text-brand-muted transition-colors hover:bg-brand-delete/15 hover:text-brand-delete focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent ${
            revealed ? "pointer-events-none opacity-0" : "opacity-100"
          }`}
        >
          <X size={16} />
        </button>
      </div>

      <button
        ref={deleteButtonRef}
        type="button"
        disabled={deleting}
        tabIndex={revealed ? 0 : -1}
        aria-hidden={!revealed}
        aria-label={`Delete search: ${search.query}`}
        onPointerDown={() => {
          deletePointerArmed.current = revealed;
        }}
        onPointerCancel={() => {
          deletePointerArmed.current = false;
        }}
        onClick={(event) => {
          const isKeyboardActivation = event.detail === 0;
          const canDelete = isKeyboardActivation || deletePointerArmed.current;
          deletePointerArmed.current = false;
          if (!canDelete) {
            event.preventDefault();
            event.stopPropagation();
            return;
          }
          onDelete(search.id);
        }}
        className={`absolute inset-y-0 right-0 z-20 flex w-[88px] items-center justify-center bg-brand-delete px-3 text-sm font-semibold text-white transition-transform duration-200 hover:brightness-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-white disabled:opacity-60 ${
          revealed ? "translate-x-0" : "pointer-events-none translate-x-full"
        }`}
      >
        {deleting ? "Deleting…" : "Delete"}
      </button>
    </div>
  );
});
