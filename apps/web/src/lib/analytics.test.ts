// @vitest-environment jsdom

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  EVENTS,
  campaignSlug,
  capture,
  capturePageview,
  analyticsPath,
  beforeSend,
  initAnalytics,
  readLinkMarkers,
  resetAnalyticsForTests,
  sanitizeEventProperties,
  trackQuestionViewed,
} from "./analytics";
import { claimMovedWork } from "./analytics-rules";

const posthog = vi.hoisted(() => ({ init: vi.fn(), capture: vi.fn(), register: vi.fn(), register_once: vi.fn(), onSessionId: vi.fn() }));
vi.mock("posthog-js/dist/module.slim", () => ({ default: posthog }));

/** PostHog's code arrives after the page: wait for it, and for what waited on it. */
const arrived = () => vi.waitFor(() => expect(posthog.onSessionId).toHaveBeenCalled());
const now = { timestamp: expect.any(Date) };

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
      narrowed: true,
      query: "is despair a sin",
      query_text: "is despair a sin",
      email: "someone@example.com",
      token: "secret",
      document_id: "3f2b8c1e-1d2a-4c5b-9e8f-0a1b2c3d4e5f",
      $current_url: "https://theo-corpus.com/search?q=private",
    })).toEqual({ audience: "guest", narrowed: true });
  });

  it("drops values outside their closed set", () => {
    expect(sanitizeEventProperties("search_completed", {
      audience: "admin",
      outcome: "Why does God allow suffering?",
      result_count: -1,
    })).toEqual({});
  });

  it("names a question page by the ID the API served, and by nothing else", async () => {
    expect(sanitizeEventProperties("example_search_started", { slug: "why-forgive" })).toEqual({});
    trackQuestionViewed({ questionId: "why-forgive", passageCount: 12, isGuest: true });
    await arrived();
    expect(posthog.capture).toHaveBeenLastCalledWith("example_viewed",
      expect.objectContaining({ audience: "guest", slug: "why-forgive", available: true, passage_count: 12 }), now);
    expect(sanitizeEventProperties("example_search_started", { slug: "why-forgive" })).toEqual({ slug: "why-forgive" });
    expect(sanitizeEventProperties("example_search_started", { slug: "why does God allow it" })).toEqual({});
    expect(analyticsPath("/questions/why-does-god-allow-suffering")).toBe("/questions/[question]");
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
    expect(new Set(kinds)).toEqual(new Set(["question", "oneOf", "flag", "count", "collection", "collections"]));
  });
});

describe("capture", () => {
  it("sends the sanitized properties only", async () => {
    initAnalytics();
    await arrived();
    capture("passage_copied", { audience: "guest", collection: "bible", text: "In the beginning" } as never);
    expect(posthog.capture).toHaveBeenCalledWith("passage_copied", { audience: "guest", collection: "bible" });
  });

  it("keeps what happens before PostHog arrives, in order, with its own page and time", async () => {
    window.history.replaceState(null, "", "/reader/guest/3f2b8c1e-1d2a-4c5b-9e8f-0a1b2c3d4e5f?anchor=x");
    const before = Date.now();
    capturePageview(window.location.pathname);
    capture("passage_copied", { audience: "guest", collection: "bible", text: "In the beginning" } as never);
    window.history.replaceState(null, "", "/search/guest");
    expect(posthog.capture).not.toHaveBeenCalled();
    await arrived();
    const page = { $current_url: "/reader/guest/[id]", $pathname: "/reader/guest/[id]" };
    expect(posthog.capture.mock.calls).toEqual([
      ["$pageview", page, now],
      ["passage_copied", { ...page, audience: "guest", collection: "bible" }, now],
    ]);
    const { timestamp } = posthog.capture.mock.calls[0][2] as { timestamp: Date };
    expect(timestamp.getTime()).toBeGreaterThanOrEqual(before);
  });

  it("does not ask for PostHog's code before the page has loaded", async () => {
    const state = vi.spyOn(document, "readyState", "get").mockReturnValue("interactive");
    capture("passage_copied", { audience: "guest", collection: "bible" });
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(posthog.init).not.toHaveBeenCalled();
    window.dispatchEvent(new Event("load"));
    await arrived();
    expect(posthog.capture).toHaveBeenCalledTimes(1);
    state.mockRestore();
  });

  it("sends nothing without a key", async () => {
    delete process.env.NEXT_PUBLIC_POSTHOG_KEY;
    capture("passage_copied", { audience: "guest", collection: "bible" });
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(posthog.init).not.toHaveBeenCalled();
    expect(posthog.capture).not.toHaveBeenCalled();
  });

  it("never throws when PostHog fails", async () => {
    initAnalytics();
    await arrived();
    posthog.capture.mockImplementationOnce(() => { throw new Error("blocked"); });
    expect(() => capture("passage_copied", { audience: "guest", collection: "bible" })).not.toThrow();
    posthog.init.mockImplementationOnce(() => { throw new Error("blocked"); });
    resetAnalyticsForTests();
    vi.clearAllMocks();
    expect(() => capture("passage_copied", { audience: "guest", collection: "bible" })).not.toThrow();
    await vi.waitFor(() => expect(posthog.init).toHaveBeenCalled());
    expect(() => capture("passage_copied", { audience: "guest", collection: "bible" })).not.toThrow();
    expect(posthog.capture).not.toHaveBeenCalled();
  });
});

describe("the outgoing allowlist", () => {
  it("passes declared events and pageviews, and drops every other event", () => {
    expect(beforeSend({ event: "$autocapture", properties: {} })).toBeNull();
    expect(beforeSend({ event: "$pageleave", properties: {} })).toBeNull();
    expect(beforeSend({ event: "$pageview", properties: {} })).not.toBeNull();
    expect(beforeSend({ event: "passage_copied", properties: {} })).not.toBeNull();
  });

  it("keeps only named SDK fields, route templates, our super properties and the event's own", () => {
    const result = beforeSend({
      event: "passage_copied",
      properties: {
        token: "phc_x", distinct_id: "anon", $browser: "Chrome",
        $current_url: "https://theo-corpus.com/reader/3f2b8c1e-1d2a-4c5b-9e8f-0a1b2c3d4e5f?anchor=x",
        $session_entry_pathname: "/reader/guest/sample%40example.test",
        $session_entry_url: "https://theo-corpus.com/?q=private",
        $referrer: "https://example.com/?secret=value",
        $referring_domain: "example.com",
        ph_keyword: "private words", $session_entry_ph_keyword: "private words",
        $session_entry_oppref: "x", $session_entry_bfcid: "y", gclid: "z", utm_source: "news",
        title: "Summa Theologiae", $timezone: "America/New_York", $raw_user_agent: "UA",
        internal: true, campaign: "fr-mike",
        audience: "guest", collection: "bible", text: "In the beginning",
      },
      $set_once: { $initial_referrer: "https://example.com/?secret=value" },
    });
    expect(result).toEqual({
      event: "passage_copied",
      properties: {
        token: "phc_x", distinct_id: "anon", $browser: "Chrome",
        $current_url: "/reader/[id]",
        $session_entry_pathname: "/reader/guest/[id]",
        $referring_domain: "example.com",
        internal: true, campaign: "fr-mike",
        audience: "guest", collection: "bible",
      },
    });
  });
});

describe("paths", () => {
  it("reports route templates only", () => {
    expect(analyticsPath("/search/guest")).toBe("/search/guest");
    expect(analyticsPath("https://theo-corpus.com/guest/sources/?q=x")).toBe("/guest/sources");
    expect(analyticsPath("/reader/3f2b8c1e-1d2a-4c5b-9e8f-0a1b2c3d4e5f")).toBe("/reader/[id]");
    expect(analyticsPath("/reader/guest/sample%40example.test")).toBe("/reader/guest/[id]");
    expect(analyticsPath("/someone%40example.com")).toBe("/other");
    expect(analyticsPath("/search/is-despair-a-sin")).toBe("/other");
    expect(analyticsPath("/reader/guest")).toBe("/other");
  });
});

describe("link markers", () => {
  it("accepts slugs only", () => {
    expect(campaignSlug("fr-mike")).toBe("fr-mike");
    expect(campaignSlug(" Fr-Mike ")).toBe("fr-mike");
    expect(campaignSlug("spring2027")).toBe("spring2027");
    expect(campaignSlug("parish-2026")).toBe("parish-2026");
    // Identifiers are refused: a document UUID, a hex ID, a long number.
    for (const id of ["3f2b8c1e-1d2a-4c5b-9e8f-0a1b2c3d4e5f", "3f2b8c1e1d2a4c5b9e8f0a1b2c3d4e5f", "user-9f8e7d6c5b", "deadbeef42", "ref-123456"]) {
      expect(campaignSlug(id), id).toBeNull();
    }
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

  it("marks the browser internal, keeps the first campaign, and cleans the address bar", async () => {
    window.history.replaceState(null, "", "/search/guest?internal=1&ref=fr-mike&x=1#top");
    let searchAtInit = "";
    posthog.init.mockImplementationOnce(() => { searchAtInit = window.location.search; });
    initAnalytics();
    await arrived();
    // Gone before PostHog starts, so not even its session-entry fields see them.
    expect(searchAtInit).toBe("?x=1");
    expect(posthog.register).toHaveBeenCalledWith({ internal: true });
    expect(posthog.register_once).toHaveBeenCalledWith({ internal: false });
    expect(posthog.register_once).toHaveBeenCalledWith({ campaign: "fr-mike" });
    expect(window.location.pathname + window.location.search + window.location.hash).toBe("/search/guest?x=1#top");
  });

  it("hands the markers to the next page when this one is left before PostHog starts", async () => {
    // What a page left early leaves in the tab: its address was already cleaned.
    window.sessionStorage.setItem("tc_link_markers", JSON.stringify({ internal: true, campaign: "fr-mike" }));
    window.history.replaceState(null, "", "/search/guest");
    initAnalytics();
    expect(window.sessionStorage.getItem("tc_link_markers")).not.toBeNull();
    await arrived();
    expect(posthog.register).toHaveBeenCalledWith({ internal: true });
    expect(posthog.register_once).toHaveBeenCalledWith({ campaign: "fr-mike" });
    expect(window.sessionStorage.getItem("tc_link_markers")).toBeNull();
  });

  it("does not register a rejected campaign", async () => {
    window.history.replaceState(null, "", "/?ref=someone@example.com");
    initAnalytics();
    await arrived();
    expect(posthog.register_once).not.toHaveBeenCalledWith(expect.objectContaining({ campaign: expect.anything() }));
    expect(window.location.search).toBe("");
  });
});

describe("signup_completed", () => {
  it("is sent once from the auth callback's cookie, which is then deleted", async () => {
    document.cookie = "tc_signup_completed=google; path=/";
    initAnalytics();
    // Still there for the next page, should this one be left before PostHog starts.
    expect(document.cookie).toContain("tc_signup_completed=google");
    initAnalytics();
    await arrived();
    expect(posthog.capture).toHaveBeenCalledWith("signup_completed", expect.objectContaining({ method: "google" }), now);
    expect(document.cookie).not.toContain("tc_signup_completed");
    resetAnalyticsForTests();
    vi.clearAllMocks();
    initAnalytics();
    await arrived();
    expect(posthog.capture).not.toHaveBeenCalled();
  });

  it("ignores a cookie value outside the closed set", async () => {
    document.cookie = "tc_signup_completed=someone%40example.com; path=/";
    initAnalytics();
    await arrived();
    expect(posthog.capture).not.toHaveBeenCalled();
  });
});

describe("guest claims", () => {
  it("count as a success only when they moved trial work", () => {
    expect(claimMovedWork({ searches_imported: 2, passages_saved: 0 })).toBe(true);
    expect(claimMovedWork({ searches_imported: 0, passages_saved: 1 })).toBe(false);
    expect(claimMovedWork({ searches_imported: 0, passages_saved: 0 })).toBe(false);
    expect(claimMovedWork({})).toBe(false);
  });
});
