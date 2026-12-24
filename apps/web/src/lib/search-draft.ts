import type { SearchPreferenceDraft } from "./api";
import { SCOPE_FACETS, scopeOptions, type ScopeFacet, type ScopeSelection } from "./collection-scopes";
import { ALL_COLLECTION_KEYS, canonicalCollectionKey } from "./collections";


export type StandardQuota = 3 | 4 | 5;
export type SearchQuota = StandardQuota | 10;

export interface SearchDraftInitial {
  readonly preferred_translation?: unknown;
  readonly default_collections?: unknown;
  readonly default_quota?: unknown;
  readonly last_standard_quota?: unknown;
}

/** The values of one collection the user turned off, per facet (5.1a; documents, the
 * work filter). */
export type ScopeExclusions = Readonly<Record<ScopeFacet, readonly string[]>>;

export interface SearchDraft {
  readonly collections: readonly string[];
  readonly translation: string;
  readonly quota: SearchQuota;
  readonly lastStandardQuota: StandardQuota;
  readonly focusedEligible: boolean;
  readonly preferences: SearchPreferenceDraft | null;
  /** Only selected collections the user narrowed; a genre selection is never a collection. */
  readonly excluded: Readonly<Record<string, ScopeExclusions>>;
  /** `filters.scopes` for the request: per narrowed collection, the values searched. */
  readonly scopes: Readonly<Record<string, ScopeSelection>> | undefined;
}

export type SearchDraftEvent =
  | { readonly type: "collection-toggled"; readonly collection: string }
  | { readonly type: "quota-selected"; readonly quota: SearchQuota }
  // No control sends this until a second translation exists (see CollectionToggles).
  | { readonly type: "translation-selected"; readonly translation: string }
  | { readonly type: "genre-toggled"; readonly collection: string; readonly genre: string }
  | { readonly type: "issuer-toggled"; readonly collection: string; readonly issuer: string }
  | { readonly type: "document-toggled"; readonly collection: string; readonly document: string }
  | { readonly type: "scope-only"; readonly collection: string; readonly facet: ScopeFacet; readonly value: string }
  | { readonly type: "scope-all"; readonly collection: string; readonly facet: ScopeFacet }
  | { readonly type: "scopes-cleared" };

/** Every Bible document is the World English Bible, Catholic Edition, so it is the only
 * translation. "CPDV" (the old stored default) and "douay-rheims" named translations the
 * corpus never held; a stored preference, saved draft or past search may still carry them. */
export const BIBLE_TRANSLATION = "WEB-C";
const OLD_TRANSLATION_ALIASES = new Set<unknown>(["CPDV", "douay-rheims"]);

/** "WEB-C" for "WEB-C" or an old alias; null for anything else. */
export function canonicalTranslation(value: unknown): string | null {
  return value === BIBLE_TRANSLATION || OLD_TRANSLATION_ALIASES.has(value) ? BIBLE_TRANSLATION : null;
}
const STANDARD_QUOTAS = new Set<unknown>([3, 4, 5]);

export const DEFAULT_GUEST_SEARCH_PREFERENCES: SearchPreferenceDraft = {
  preferred_translation: BIBLE_TRANSLATION,
  // A first search covers every collection (Carter, 17 Dec 2026).
  default_collections: [...ALL_COLLECTION_KEYS],
  default_quota: 3,
  last_standard_quota: 3,
};

function isStandardQuota(value: unknown): value is StandardQuota {
  return STANDARD_QUOTAS.has(value);
}

/** Saved collections in today's vocabulary: an old key (a preference or a guest's draft
 * from before 5.1b.2) becomes its new one, whole, and the debounced save stores it. */
function normalizeCollections(values: unknown): string[] {
  if (!Array.isArray(values)) return [...DEFAULT_GUEST_SEARCH_PREFERENCES.default_collections];
  const valid = values
    .filter((value): value is string => typeof value === "string")
    .map(canonicalCollectionKey)
    .filter((value) => ALL_COLLECTION_KEYS.includes(value));
  const unique = [...new Set(valid)];
  return unique.length > 0 ? unique : [...DEFAULT_GUEST_SEARCH_PREFERENCES.default_collections];
}

const NO_EXCLUSIONS: Readonly<Record<string, ScopeExclusions>> = Object.freeze({});
const NOTHING_OFF: ScopeExclusions = Object.freeze({ genres: [], issuers: [], documents: [] });

function scopeValues(collection: string, facet: ScopeFacet): string[] {
  return scopeOptions(collection)?.[facet].map((option) => option.value) ?? [];
}

function requestScopes(
  excluded: Readonly<Record<string, ScopeExclusions>>,
): Record<string, ScopeSelection> | undefined {
  const scopes: Record<string, ScopeSelection> = {};
  for (const [collection, off] of Object.entries(excluded)) {
    const selection: ScopeSelection = {};
    for (const facet of SCOPE_FACETS) {
      if (off[facet].length > 0) {
        selection[facet] = scopeValues(collection, facet).filter((value) => !off[facet].includes(value));
      }
    }
    scopes[collection] = selection;
  }
  return Object.keys(scopes).length > 0 ? scopes : undefined;
}

function buildSearchDraft(
  collections: readonly string[],
  translation: string,
  quota: SearchQuota,
  lastStandardQuota: StandardQuota,
  excludedValues: Readonly<Record<string, ScopeExclusions>> = NO_EXCLUSIONS,
): SearchDraft {
  const collectionSnapshot = Object.freeze([...collections]);
  const focusedEligible = collectionSnapshot.length === 1;
  const preferences = collectionSnapshot.length === 0 ? null : Object.freeze({
    preferred_translation: translation,
    default_collections: [...collectionSnapshot],
    default_quota: quota,
    last_standard_quota: lastStandardQuota,
  });
  // A collection that is no longer selected keeps no hidden filter.
  const excluded = Object.freeze(Object.fromEntries(
    Object.entries(excludedValues)
      .filter(([collection, off]) => collectionSnapshot.includes(collection)
        && SCOPE_FACETS.some((facet) => off[facet].length > 0))
      .map(([collection, off]) => [collection, Object.freeze(Object.fromEntries(
        SCOPE_FACETS.map((facet) => [facet, Object.freeze([...off[facet]])]),
      ) as ScopeExclusions)]),
  ));
  const scopes = requestScopes(excluded);
  return Object.freeze({
    collections: collectionSnapshot,
    translation,
    quota,
    lastStandardQuota,
    focusedEligible,
    preferences,
    excluded,
    scopes: scopes && Object.freeze(scopes),
  });
}

function withExclusions(draft: SearchDraft, collection: string, facet: ScopeFacet, off: readonly string[]): SearchDraft {
  const current = draft.excluded[collection] ?? NOTHING_OFF;
  const sameSet = off.length === current[facet].length && off.every((value) => current[facet].includes(value));
  if (sameSet) return draft;
  return buildSearchDraft(
    draft.collections, draft.translation, draft.quota, draft.lastStandardQuota,
    { ...draft.excluded, [collection]: { ...current, [facet]: off } },
  );
}

/**
 * The scope rules: only a selected collection with that value can be narrowed, and at
 * least one value of each facet stays ticked, so a filter can never search nothing.
 */
function transitionScope(
  draft: SearchDraft,
  collection: string,
  facet: ScopeFacet,
  change: { readonly toggle: string } | { readonly only: string } | { readonly all: true },
): SearchDraft {
  if (!draft.collections.includes(collection)) return draft;
  const values = scopeValues(collection, facet);
  const off = draft.excluded[collection]?.[facet] ?? [];
  if ("all" in change) return withExclusions(draft, collection, facet, []);
  const value = "toggle" in change ? change.toggle : change.only;
  if (!values.includes(value)) return draft;
  if ("only" in change) {
    return withExclusions(draft, collection, facet, values.filter((other) => other !== value));
  }
  if (off.includes(value)) {
    return withExclusions(draft, collection, facet, off.filter((other) => other !== value));
  }
  if (off.length + 1 >= values.length) return draft;
  return withExclusions(draft, collection, facet, [...off, value]);
}

export function createSearchDraft(initial: SearchDraftInitial): SearchDraft {
  const collections = normalizeCollections(initial.default_collections);
  const translation = canonicalTranslation(initial.preferred_translation) ?? BIBLE_TRANSLATION;
  let lastStandardQuota = isStandardQuota(initial.last_standard_quota)
    ? initial.last_standard_quota
    : isStandardQuota(initial.default_quota) ? initial.default_quota : 3;
  let quota: SearchQuota;
  if (initial.default_quota === 10 && collections.length === 1) {
    quota = 10;
  } else if (isStandardQuota(initial.default_quota)) {
    quota = initial.default_quota;
    lastStandardQuota = quota;
  } else {
    quota = lastStandardQuota;
  }
  return buildSearchDraft(collections, translation, quota, lastStandardQuota);
}

export function transitionSearchDraft(draft: SearchDraft, event: SearchDraftEvent): SearchDraft {
  switch (event.type) {
    case "genre-toggled":
      return transitionScope(draft, event.collection, "genres", { toggle: event.genre });
    case "issuer-toggled":
      return transitionScope(draft, event.collection, "issuers", { toggle: event.issuer });
    case "document-toggled":
      return transitionScope(draft, event.collection, "documents", { toggle: event.document });
    case "scope-only":
      return transitionScope(draft, event.collection, event.facet, { only: event.value });
    case "scope-all":
      return transitionScope(draft, event.collection, event.facet, { all: true });
    case "scopes-cleared":
      // New Search starts over: the filter is hidden behind the caret, so it must not
      // carry into the next question unseen. Collections, quota and translation stay.
      return draft.scopes === undefined
        ? draft
        : buildSearchDraft(draft.collections, draft.translation, draft.quota, draft.lastStandardQuota);
  }

  if (event.type === "collection-toggled") {
    if (!ALL_COLLECTION_KEYS.includes(event.collection)) return draft;
    const collections = draft.collections.includes(event.collection)
      ? draft.collections.filter((collection) => collection !== event.collection)
      : [...draft.collections, event.collection];
    const quota = draft.quota === 10 && collections.length !== 1
      ? draft.lastStandardQuota
      : draft.quota;
    return buildSearchDraft(
      collections, draft.translation, quota, draft.lastStandardQuota, draft.excluded);
  }

  if (event.type === "quota-selected") {
    if (event.quota === 10) {
      if (!draft.focusedEligible || draft.quota === 10) return draft;
      return buildSearchDraft(
        draft.collections, draft.translation, 10, draft.lastStandardQuota, draft.excluded);
    }
    if (draft.quota === event.quota && draft.lastStandardQuota === event.quota) return draft;
    return buildSearchDraft(
      draft.collections, draft.translation, event.quota, event.quota, draft.excluded);
  }

  const translation = canonicalTranslation(event.translation);
  if (translation === null || translation === draft.translation) return draft;
  return buildSearchDraft(
    draft.collections,
    translation,
    draft.quota,
    draft.lastStandardQuota,
    draft.excluded,
  );
}
