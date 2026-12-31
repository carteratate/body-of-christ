"use client";

import { useRef, useState, type CSSProperties } from "react";
import { ISSUER_HEADINGS, SCOPED_COLLECTIONS, scopeOptions } from "@/lib/collection-scopes";
import { COLLECTIONS, collectionPillStyle, hexToRgb } from "@/lib/collections";
import type { ScopeEvent, ScopeExclusions } from "@/lib/search-draft";
import { GenreFilter } from "./GenreFilter";
import { TranslationChoice } from "./TranslationChoice";
import styles from "./CollectionToggles.module.css";

// What a collection's caret filters by, for its accessible name: "work" (Catechism),
// "kind" (Roman Curia), "kind and pope" (Papal documents).
function filterNoun(collection: string): string {
  const facets = SCOPED_COLLECTIONS[collection] ?? [];
  if (facets.includes("documents")) return "work";
  if (!facets.includes("issuers")) return "kind";
  return `kind and ${(ISSUER_HEADINGS[collection]?.heading ?? "Pope").toLowerCase()}`;
}

interface CollectionTogglesProps {
  activeCollections: readonly string[];
  onToggle: (collection: string) => void;
  /** Genre and issuer filters (5.1a); a collection without options has no caret. */
  excluded?: Readonly<Record<string, ScopeExclusions>>;
  onScopeEvent?: (event: ScopeEvent) => void;
  /** While a search runs its request is frozen: the carets stay but do nothing. */
  scopesLocked?: boolean;
  /** The Bible to search. Its pill has a caret only while there is a choice to make. */
  translation?: string;
  onChooseTranslation?: (translation: string) => void;
}

function Caret() {
  return (
    <svg className={styles.caret} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M6 15l6-6 6 6" />
    </svg>
  );
}

export function CollectionToggles({
  activeCollections,
  onToggle,
  excluded = {},
  onScopeEvent,
  scopesLocked = false,
  translation,
  onChooseTranslation,
}: CollectionTogglesProps) {
  const [scopeOpen, setScopeOpen] = useState<string | null>(null);
  const openCue = useRef<HTMLButtonElement | null>(null);
  // A search starting closes the panel for good, not just while it runs.
  if (scopesLocked && scopeOpen !== null) setScopeOpen(null);

  return (
    <div className="flex flex-wrap items-center gap-1.5 max-md:justify-center">

      {COLLECTIONS.map((col) => {
        const isActive = activeCollections.includes(col.key);
        const rgb = hexToRgb(col.hex);
        const pillStyle = collectionPillStyle(col, isActive);

        const chooses = col.key === "bible" && translation !== undefined && onChooseTranslation !== undefined;
        if (chooses || (onScopeEvent && scopeOptions(col.key))) {
          // The pill keeps its width: selecting slides the name left and shows the caret.
          const open = isActive && scopeOpen === col.key;
          return (
            <div
              key={col.key}
              className={styles.scoped}
              data-active={isActive}
              style={{
                ...pillStyle,
                "--rgb": rgb,
                "--c": col.color,
              } as CSSProperties}
            >
              <button
                type="button"
                className={styles.name}
                onClick={() => {
                  if (isActive && scopeOpen === col.key) setScopeOpen(null);
                  onToggle(col.key);
                }}
                aria-pressed={isActive}
              >
                {col.label}
              </button>
              <button
                type="button"
                className={styles.cue}
                onClick={(event) => {
                  openCue.current = event.currentTarget;
                  setScopeOpen(open ? null : col.key);
                }}
                aria-haspopup="dialog"
                aria-expanded={open}
                aria-label={chooses
                  ? `Choose the ${col.label} translation` : `Filter ${col.label} by ${filterNoun(col.key)}`}
                aria-hidden={!isActive}
                disabled={scopesLocked}
                tabIndex={isActive ? 0 : -1}
              >
                <Caret />
              </button>
              {open && chooses && (
                <TranslationChoice
                  collection={col}
                  anchor={openCue}
                  chosen={translation}
                  onChoose={onChooseTranslation}
                  onClose={() => setScopeOpen(null)}
                />
              )}
              {open && !chooses && onScopeEvent && (
                <GenreFilter
                  collection={col}
                  anchor={openCue}
                  excluded={excluded[col.key]}
                  onEvent={onScopeEvent}
                  onClose={() => setScopeOpen(null)}
                />
              )}
            </div>
          );
        }

        return (
          <button
            key={col.key}
            onClick={() => onToggle(col.key)}
            aria-pressed={isActive}
            className="rounded-full px-3 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
            style={pillStyle}
          >
            {col.label}
          </button>
        );
      })}
    </div>
  );
}
