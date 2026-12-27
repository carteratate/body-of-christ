// @vitest-environment jsdom

import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  clearGuestPreferenceDraft,
  getGuestPreferenceDraft,
  saveGuestPreferenceDraft,
} from "./trial";


describe("guest preference draft", () => {
  beforeEach(() => {
    const values = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => values.set(key, value),
      removeItem: (key: string) => values.delete(key),
      clear: () => values.clear(),
    });
  });

  it("starts with every collection", () => {
    expect(getGuestPreferenceDraft()).toEqual({
      preferred_translation: "WEB-C",
      default_collections: [
        "bible", "catechism", "summa", "papal", "councils", "church-fathers",
        "theologians", "church-law", "roman-curia",
      ],
    });
  });

  it("stores and clears the transferable fields", () => {
    saveGuestPreferenceDraft({
      preferred_translation: "douay-rheims",
      default_collections: ["bible"],
    });

    // A draft saved with an old translation label reads back as WEB-C.
    expect(getGuestPreferenceDraft()).toEqual({
      preferred_translation: "WEB-C",
      default_collections: ["bible"],
    });

    clearGuestPreferenceDraft();
    expect(getGuestPreferenceDraft().default_collections).toHaveLength(9);
  });
});
