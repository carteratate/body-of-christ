// @vitest-environment jsdom

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  EVENTS,
  campaignSlug,
  capture,
  initAnalytics,
  noteSignedInUser,
  readLinkMarkers,
  resetAnalyticsForTests,
  sanitizeAnalyticsProperties,
  sanitizeEventProperties,
} from "./analytics";

const posthog = vi.hoisted(() => ({ init: vi.fn(), capture: vi.fn(), register: vi.fn(), register_once: vi.fn() }));
vi.mock("posthog-js", () => ({ default: posthog }));

beforeEach(() => {
  process.env.NEXT_PUBLIC_POSTHOG_KEY = "test-key";
  window.history.replaceState(null, "", "/");
  window.localStorage.clear();
});

afterEach(() => {
  delete process.env.NEXT_PUBLIC_POSTHOG_KEY;
  resetAnalyticsForTests();
  vi.clearAllMocks();
});

describe("event properties", () => {
  it("drops every property an event does not declare", () => {
    expect(sanitizeEventProperties("search_started", {
      audience: "guest",
      quota: 5,
      query: "is despair a sin",
      query_text: "is despair a sin",
      email: "someone@example.com",
      token: "secret",
      document_id: "3f2b8c1e-1d2a-4c5b-9e8f-0a1b2c3d4e5f",
      $current_url: "https://theo-corpus.com/search?q=private",
    })).toEqual({ audience: "guest", quota: 5 });
  });

  it("drops values outside their closed set", () => {
    expect(sanitizeEventProperties("search_completed", {
      audience: "admin",
      outcome: "Why does God allow suffering?",
      quota: 7,
      focused: "yes",
      result_count: -1,
    })).toEqual({});
  });

  it("keeps only known collection keys, translating old ones", () => {
    expect(sanitizeEventProperties("search_started", {
      collections: ["summa", "canon-law", "my private notes", "summa"],
    })).toEqual({ collections: ["church-law", "summa"] });
    expect(sanitizeEventProperties("passage_copied", { collection: "a passage's text" })).toEqual({});
  });

  it("rounds and caps counts", () => {
    expect(sanitizeEventProperties("search_completed", { wait_ms: 1234.6, result_count: 5000 }))
      .toEqual({ wait_ms: 1235, result_count: 100 });
  });

  it("refuses an undeclared event", () => {
    expect(sanitizeEventProperties("search_query_typed", { audience: "guest" })).toBeNull();
  });

  it("declares no free-text property anywhere", () => {
    const kinds = Object.values(EVENTS).flatMap((specs) => Object.values(specs).map((spec) => spec.kind));
    expect(new Set(kinds)).toEqual(new Set(["oneOf", "flag", "count", "collection", "collections"]));
  });
});

describe("capture", () => {
  it("sends the sanitized properties only", () => {
    capture("passage_copied", { audience: "guest", collection: "bible", text: "In the beginning" } as never);
    expect(posthog.capture).toHaveBeenCalledWith("passage_copied", { audience: "guest", collection: "bible" });
  });

  it("sends nothing without a key", () => {
    delete process.env.NEXT_PUBLIC_POSTHOG_KEY;
    capture("passage_copied", { audience: "guest", collection: "bible" });
    expect(posthog.init).not.toHaveBeenCalled();
    expect(posthog.capture).not.toHaveBeenCalled();
  });

  it("never throws when PostHog fails", () => {
    posthog.capture.mockImplementationOnce(() => { throw new Error("blocked"); });
    expect(() => capture("passage_copied", { audience: "guest", collection: "bible" })).not.toThrow();
    posthog.init.mockImplementationOnce(() => { throw new Error("blocked"); });
    resetAnalyticsForTests();
    expect(() => capture("passage_copied", { audience: "guest", collection: "bible" })).not.toThrow();
  });
});

describe("what PostHog adds itself", () => {
  it("reduces URLs to an ID-free path and drops referrer URLs, titles and ad parameters", () => {
    expect(sanitizeAnalyticsProperties({
      $current_url: "https://theo-corpus.com/reader/3f2b8c1e-1d2a-4c5b-9e8f-0a1b2c3d4e5f?anchor=x",
      $pathname: "/reader/3f2b8c1e-1d2a-4c5b-9e8f-0a1b2c3d4e5f",
      $referrer: "https://example.com/?secret=value",
      $initial_referrer: "https://example.com/?secret=value",
      $session_entry_referrer: "https://example.com/?secret=value",
      $session_entry_url: "https://theo-corpus.com/search?restore=3f2b8c1e-1d2a-4c5b-9e8f-0a1b2c3d4e5f",
      $session_entry_utm_source: "x",
      $referring_domain: "example.com",
      $session_entry_referring_domain: "example.com",
      title: "Summa Theologiae — TheoCorpus",
      utm_source: "newsletter",
      $initial_utm_campaign: "x",
      gclid: "abc",
      internal: true,
      campaign: "fr-mike",
    })).toEqual({
      $current_url: "/reader/[id]",
      $pathname: "/reader/[id]",
      $session_entry_url: "/search",
      $referring_domain: "example.com",
      $session_entry_referring_domain: "example.com",
      internal: true,
      campaign: "fr-mike",
    });
  });
});

describe("link markers", () => {
  it("accepts slugs only", () => {
    expect(campaignSlug("fr-mike")).toBe("fr-mike");
    expect(campaignSlug(" Fr-Mike ")).toBe("fr-mike");
    expect(campaignSlug("spring2027")).toBe("spring2027");
    for (const bad of ["someone@example.com", "5551234567", "two words", "-x", "x-", "a".repeat(41), "", "ref/../x", "café"]) {
      expect(campaignSlug(bad), bad).toBeNull();
    }
  });

  it("reads internal and the campaign, and leaves the other parameters", () => {
    expect(readLinkMarkers("?internal=1&ref=fr-mike&utm_campaign=other&utm_source=x&restore=abc")).toEqual({
      internal: true,
      campaign: "fr-mike",
      remainingSearch: "?restore=abc",
      changed: true,
    });
    expect(readLinkMarkers("?ref=someone@example.com&utm_campaign=Advent-Push")).toMatchObject({
      internal: null, campaign: "advent-push", remainingSearch: "",
    });
    expect(readLinkMarkers("?restore=abc")).toEqual({ internal: null, campaign: null, remainingSearch: "?restore=abc", changed: false });
  });

  it("marks the browser internal, keeps the first campaign, and cleans the address bar", () => {
    window.history.replaceState(null, "", "/search/guest?internal=1&ref=fr-mike&x=1#top");
    initAnalytics();
    expect(posthog.register).toHaveBeenCalledWith({ internal: true });
    expect(posthog.register_once).toHaveBeenCalledWith({ internal: false });
    expect(posthog.register_once).toHaveBeenCalledWith({ campaign: "fr-mike" });
    expect(window.location.pathname + window.location.search + window.location.hash).toBe("/search/guest?x=1#top");
  });

  it("does not register a rejected campaign", () => {
    window.history.replaceState(null, "", "/?ref=someone@example.com");
    initAnalytics();
    expect(posthog.register_once).not.toHaveBeenCalledWith(expect.objectContaining({ campaign: expect.anything() }));
    expect(window.location.search).toBe("");
  });
});

describe("signup_completed", () => {
  const now = Date.parse("2026-12-16T12:00:00Z");

  it("counts a new account once per browser", () => {
    const user = { id: "u1", created_at: "2026-12-16T11:55:00Z", app_metadata: { provider: "google" } };
    noteSignedInUser(user, now);
    noteSignedInUser(user, now);
    expect(posthog.capture).toHaveBeenCalledTimes(1);
    expect(posthog.capture).toHaveBeenCalledWith("signup_completed", { method: "google" });
  });

  it("does not count an older account signing in", () => {
    noteSignedInUser({ id: "u2", created_at: "2026-12-01T00:00:00Z", app_metadata: { provider: "email" } }, now);
    expect(posthog.capture).not.toHaveBeenCalled();
  });
});
