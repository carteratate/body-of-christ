// @vitest-environment jsdom

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { beforeEach, describe, expect, it } from "vitest";

import { COLLECTIONS, UNRELEASED_COLLECTIONS } from "./collections";
import { filtersFor } from "./search-experience/useSearchPageExperience";
import { createSearchDraft, DEFAULT_GUEST_SEARCH_PREFERENCES } from "./search-draft";
import { getGuestPreferenceDraft } from "./trial";

// The evaluation platform benchmarks what a fresh visitor's first search sends (#689).
// It records that here; services/api/tests/test_theoeval_suites.py checks the API side.
// jsdom replaces URL, so resolve the path with node:path rather than new URL(..., import.meta.url).
const RECORDED = resolve(
  dirname(fileURLToPath(import.meta.url)), "../../../../services/api/theoeval/suites/fresh_visitor.json",
);

interface Recorded {
  readonly collections: string[];
  readonly unreleased: string[];
  readonly quota: number;
  readonly translation: string;
  readonly scopes: null;
}

function freshVisitorRequest(initial = DEFAULT_GUEST_SEARCH_PREFERENCES) {
  const draft = createSearchDraft(initial);
  return {
    filters: filtersFor({
      query: "q", collections: draft.collections, translation: draft.translation, quota: draft.quota,
      scopes: draft.scopes,
    }),
    quota: draft.quota,
  };
}

describe("the fresh-visitor search the evaluation benchmarks", () => {
  const recorded = JSON.parse(readFileSync(RECORDED, "utf8")) as Recorded;

  beforeEach(() => window.localStorage.clear());

  it("is what a guest with nothing stored sends", () => {
    for (const initial of [DEFAULT_GUEST_SEARCH_PREFERENCES, getGuestPreferenceDraft()]) {
      const { filters, quota } = freshVisitorRequest(initial);
      expect(filters).toEqual({ collections: recorded.collections, translation: recorded.translation });
      expect(quota).toBe(recorded.quota);
    }
  });

  it("covers every offered collection, in the order they are listed", () => {
    expect(recorded.collections).toEqual(COLLECTIONS.map((c) => c.key));
    expect(recorded.unreleased).toEqual(UNRELEASED_COLLECTIONS.map((c) => c.key));
  });
});
