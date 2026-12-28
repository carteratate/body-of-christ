"use client";

import { COLLECTIONS, collectionPillStyle } from "@/lib/collections";

interface ResultFilterBarProps {
  submittedCollections: string[];
  visibleCollections: string[];
  onToggleVisible: (c: string) => void;
}

export function ResultFilterBar({
  submittedCollections,
  visibleCollections,
  onToggleVisible,
}: ResultFilterBarProps) {
  const ordered = COLLECTIONS.filter((c) => submittedCollections.includes(c.key));

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="text-[10px] font-medium uppercase tracking-widest text-brand-muted">
        Filter:
      </span>
      {ordered.map((col) => {
        const isVisible = visibleCollections.includes(col.key);
        return (
          <button
            key={col.key}
            onClick={() => onToggleVisible(col.key)}
            aria-pressed={isVisible}
            className="rounded-full px-3 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
            style={collectionPillStyle(col, isVisible)}
          >
            {col.label}
          </button>
        );
      })}
    </div>
  );
}
