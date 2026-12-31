"use client";

import type { ScopeEvent, ScopeExclusions } from "@/lib/search-draft";
import type { SearchDefaultPhase } from "@/lib/useSearchDefaults";
import { CollectionToggles } from "./CollectionToggles";
import { SearchBar } from "./SearchBar";
import { ResultFilterBar } from "./ResultFilterBar";

interface BottomBarProps {
  // Pre-search
  activeCollections: readonly string[];
  onToggleCollection: (c: string) => void;
  excluded?: Readonly<Record<string, ScopeExclusions>>;
  onScopeEvent?: (event: ScopeEvent) => void;
  translation?: string;
  /** Absent while there is only one Bible to search. */
  onChooseTranslation?: (translation: string) => void;
  preferenceSaveStatus?: SearchDefaultPhase;
  searchValue: string;
  onSearchChange: (v: string) => void;
  onSearch: () => void;
  loading: boolean;
  // Post-search
  isSearchActive: boolean;
  submittedCollections: string[];
  visibleCollections: string[];
  onToggleVisible: (c: string) => void;
}

// The rule along the bar's top edge (its border-t border-brand-surface). The phone
// divider draws the same one, bleeding through the bar's padding to span its width.
const BAR_RULE = "border-t border-brand-surface";

export function BottomBar({
  activeCollections,
  onToggleCollection,
  excluded,
  onScopeEvent,
  translation,
  onChooseTranslation,
  preferenceSaveStatus = null,
  searchValue,
  onSearchChange,
  onSearch,
  loading,
  isSearchActive,
  submittedCollections,
  visibleCollections,
  onToggleVisible,
}: BottomBarProps) {
  if (isSearchActive) {
    return (
      <div className="shrink-0 border-t border-brand-surface bg-brand-bg px-4 py-4 pb-5 max-md:pb-[calc(1.25rem+env(safe-area-inset-bottom))]">
        <ResultFilterBar
          submittedCollections={submittedCollections}
          visibleCollections={visibleCollections}
          onToggleVisible={onToggleVisible}
        />
      </div>
    );
  }

  return (
    <div className={`shrink-0 ${BAR_RULE} bg-brand-bg px-4 py-3 pb-4 max-md:pb-[calc(1rem+env(safe-area-inset-bottom))]`}>
      {/* Laptops: the save notice sits right of the pills, in space kept for it, so they
          never reflow. Phones: pills, a rule, then the search box; only a failed save is
          shown, under the pills, and the rest is read out. */}
      <div className="mb-2 flex items-start justify-between gap-3 max-md:mb-0 max-md:flex-col max-md:items-stretch max-md:gap-0">
        <CollectionToggles
          activeCollections={activeCollections}
          onToggle={onToggleCollection}
          excluded={excluded}
          onScopeEvent={onScopeEvent}
          scopesLocked={loading}
          translation={translation}
          onChooseTranslation={onChooseTranslation}
        />
        <span
          role="status"
          aria-live="polite"
          className={`min-h-4 shrink-0 text-right text-[11px] text-brand-muted md:min-w-24 md:pt-1.5 ${
            preferenceSaveStatus === "failed" ? "max-md:mt-2" : "max-md:sr-only"}`}
        >
          {preferenceSaveStatus === "failed" ? "Default not saved"
            : preferenceSaveStatus === "saved" ? "Default saved"
            : preferenceSaveStatus === "saving" ? "Saving default…" : ""}
        </span>
        <div aria-hidden className={`-mx-4 my-3 md:hidden ${BAR_RULE}`} />
      </div>
      <SearchBar
        value={searchValue}
        onChange={onSearchChange}
        onSubmit={onSearch}
        loading={loading}
        disabled={activeCollections.length === 0}
      />
    </div>
  );
}
