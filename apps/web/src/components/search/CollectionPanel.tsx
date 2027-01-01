"use client";

import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";

import { hexToRgb, type CollectionMeta } from "@/lib/collections";
import styles from "./CollectionPanel.module.css";

const MARGIN = 8;
const GAP = 10;
const HEADER = 48;
const MIN_LIST = 160;

/**
 * The panel that opens out of the caret in a collection's pill, the same on phone and
 * laptop, around whatever list it holds (`GenreFilter`, `TranslationChoice`). It closes
 * on any press outside it or on Escape.
 */
export function CollectionPanel({ collection, anchor, onClose, children }: {
  collection: CollectionMeta;
  /** The caret the panel grows out of. */
  anchor: RefObject<HTMLElement | null>;
  onClose: () => void;
  children: ReactNode;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  const [place, setPlace] = useState<{
    left: number; top?: number; bottom?: number; pointer: number; maxHeight: number;
  } | null>(null);
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  useLayoutEffect(() => {
    function measure() {
      const panel = panelRef.current;
      const cue = anchor.current;
      if (!panel || !cue) return;
      const rect = cue.getBoundingClientRect();
      const width = panel.offsetWidth;
      const centre = rect.left + rect.width / 2;
      const left = Math.max(MARGIN, Math.min(window.innerWidth - width - MARGIN, centre - width / 2));
      // Above the caret, as a rule (the bar sits at the bottom); below it when a long
      // question has pushed the caret near the top. The list takes what room is left,
      // less the header.
      const above = rect.top - GAP - MARGIN;
      const below = window.innerHeight - rect.bottom - GAP - MARGIN;
      const placeBelow = above < MIN_LIST + HEADER && below > above;
      setPlace({
        left,
        pointer: centre - left,
        ...(placeBelow
          ? { top: rect.bottom + GAP, maxHeight: Math.max(0, below - HEADER) }
          : { bottom: window.innerHeight - rect.top + GAP, maxHeight: Math.max(0, above - HEADER) }),
      });
    }
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [anchor]);

  // Focus moves into the panel when it opens, so Tab walks its lists; Escape and the
  // close button hand it back to the caret. A press elsewhere keeps its own target.
  // Only once it is placed and visible: a browser does not focus a hidden element.
  const placed = place !== null;
  useEffect(() => {
    if (!placed) return;
    panelRef.current?.querySelector<HTMLElement>('[role="checkbox"], [role="radio"][aria-checked="true"]')
      ?.focus({ preventScroll: true });
  }, [placed]);

  useEffect(() => {
    function handlePointerDown(event: PointerEvent) {
      const target = event.target as Node;
      if (panelRef.current?.contains(target) || anchor.current?.contains(target)) return;
      onCloseRef.current();
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      onCloseRef.current();
      anchor.current?.focus();
    }
    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [anchor]);

  const style = {
    "--rgb": hexToRgb(collection.hex),
    "--c": collection.color,
    "--pointer": `${place?.pointer ?? 0}px`,
    left: place?.left ?? 0,
    top: place?.top,
    bottom: place?.top === undefined ? place?.bottom ?? 0 : undefined,
    visibility: place ? "visible" : "hidden",
  } as CSSProperties;

  return createPortal(
    <div
      ref={panelRef}
      role="dialog"
      aria-label={`Search within ${collection.label}`}
      className={styles.panel}
      data-below={place?.top !== undefined || undefined}
      style={style}
    >
      <div className={styles.head}>
        <span className={styles.dot} aria-hidden />
        Search within {collection.label}
        <button
          type="button"
          className={styles.close}
          onClick={() => {
            onClose();
            anchor.current?.focus();
          }}
          aria-label="Close"
        >
          <X size={14} />
        </button>
      </div>
      <div className={styles.scroll} style={{ maxHeight: place ? Math.min(place.maxHeight, 380) : undefined }}>
        {children}
      </div>
    </div>,
    document.body,
  );
}
