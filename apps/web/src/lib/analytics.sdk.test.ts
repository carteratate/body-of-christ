// @vitest-environment jsdom

import { gunzipSync } from "node:zlib";
import { describe, expect, it, vi } from "vitest";

// posthog-js keeps the `fetch` it finds when it loads, so the network is stubbed first.
const requests = vi.hoisted(() => {
  const sent: { url: string; body: string }[] = [];
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    sent.push({ url: String(url), body: decodeBody(init?.body) });
    return new Response("{}", { status: 200 });
  }) as typeof fetch;
  function decodeBody(body: unknown): string {
    if (body === undefined || body === null) return "";
    if (typeof body === "string") {
      // `compression=base64` bodies are `data=<base64 JSON>`.
      const match = /^data=([\s\S]*)$/.exec(body);
      return match ? Buffer.from(decodeURIComponent(match[1]), "base64").toString("utf8") : body;
    }
    const bytes = body instanceof ArrayBuffer ? Buffer.from(new Uint8Array(body)) : Buffer.from(body as Uint8Array);
    try {
      return gunzipSync(bytes).toString("utf8");
    } catch {
      return bytes.toString("utf8");
    }
  }
  return sent;
});

import posthog from "posthog-js/dist/module.slim";
import { analyticsConfig, beforeSend, guardPersistedState } from "./analytics";

const LEAKS = ["private", "despair", "sample", "%40", "@example", "oppref", "bfcid", "gclid", "news", "anchor", "In the beginning", "google.com/search"];

// The real SDK with our configuration, unchanged apart from the user-agent filter
// (jsdom looks like a bot). Every request it makes is checked, not only events:
// PostHog's own requests (flags, config) never pass through `beforeSend`.
describe("what the real posthog-js sends", () => {
  it("sends only allowlisted events and fields, in every request", async () => {
    Object.defineProperty(document, "referrer", { value: "https://www.google.com/search?q=is+despair+a+sin", configurable: true });
    window.history.replaceState(null, "", "/reader/guest/sample%40example.test?ph_keyword=private+words&oppref=x&bfcid=y&gclid=z&utm_source=news&anchor=p1");

    // State an older build left behind: the full landing URL and referrer, stored.
    const stale = JSON.stringify({
      distinct_id: "keep-me",
      $device_id: "keep-me",
      $initial_person_info: {
        r: "https://www.google.com/search?q=is+despair+a+sin",
        u: "https://theo-corpus.com/reader/guest/sample%40example.test?ph_keyword=private+words",
      },
    });
    window.localStorage.setItem("ph_phc_test_posthog", stale);
    document.cookie = `ph_phc_test_posthog=${encodeURIComponent(stale)}; path=/`;

    const captured: { event: string; properties: Record<string, unknown>; $set?: unknown; $set_once?: unknown }[] = [];
    const instance = posthog.init("phc_test", {
      ...analyticsConfig(),
      opt_out_useragent_filter: true,
      before_send: [beforeSend, (result) => {
        if (result) captured.push(JSON.parse(JSON.stringify(result)));
        return result;
      }],
    }, "sdk-test")!;
    guardPersistedState(instance);

    instance.register({ internal: false, campaign: "fr-mike" });
    instance.capture("$pageview", { $current_url: "/reader/guest/[id]" });
    instance.capture("passage_copied", { audience: "guest", collection: "bible", text: "In the beginning" });
    instance.capture("$autocapture", { $elements: [] });
    instance.capture("$exception", { $exception_message: "x" });
    await vi.waitFor(() => expect(requests.filter((request) => request.url.includes("/e/")).length).toBeGreaterThan(0), { timeout: 5000 });
    await new Promise((resolve) => setTimeout(resolve, 1500));

    // Events: only the declared ones, with only allowlisted fields.
    expect(captured.map((event) => event.event)).toEqual(["$pageview", "passage_copied"]);
    const allowed = new Set([
      "token", "distinct_id", "$device_id", "$session_id", "$window_id", "$pageview_id",
      "$insert_id", "$time", "$lib", "$lib_version", "$is_identified", "$process_person_profile",
      "$browser", "$browser_version", "$os", "$os_version", "$device_type",
      "$screen_height", "$screen_width", "$viewport_height", "$viewport_width",
      "$host", "$referring_domain", "$session_entry_referring_domain",
      "$current_url", "$pathname", "$session_entry_pathname",
      "internal", "campaign", "audience", "collection",
    ]);
    for (const event of captured) {
      for (const key of Object.keys(event.properties)) expect(allowed, `${event.event}: ${key}`).toContain(key);
      expect(event.$set).toBeUndefined();
      expect(event.$set_once).toBeUndefined();
    }
    expect(captured[0].properties).toMatchObject({ $current_url: "/reader/guest/[id]", internal: false, campaign: "fr-mike" });

    // The referring host still reaches events, as the session's entry referrer.
    expect(captured[0].properties.$session_entry_referring_domain).toBe("www.google.com");

    // What the SDK keeps in this browser: the anonymous ID survives, no URL does.
    expect(instance.get_distinct_id()).toBe("keep-me");
    const stored = [
      decodeURIComponent(document.cookie),
      ...Object.keys(window.localStorage).map((key) => `${key}=${window.localStorage.getItem(key)}`),
      ...Object.keys(window.sessionStorage).map((key) => `${key}=${window.sessionStorage.getItem(key)}`),
    ].join("\n");
    expect(stored).toContain("ph_phc_test_posthog");
    for (const leak of LEAKS) expect(stored, `stored: ${leak}`).not.toContain(leak);

    // Every request on the wire, whatever made it.
    expect(requests.length).toBeGreaterThan(0);
    expect(requests.some((request) => request.url.includes("/flags"))).toBe(false);
    // The event bodies were decoded, so the leak checks below read real payloads.
    expect(requests.some((request) => request.body.includes("passage_copied"))).toBe(true);
    for (const request of requests) {
      for (const leak of LEAKS) {
        expect(request.url + request.body, `${request.url}: ${leak}`).not.toContain(leak);
      }
    }
  });
});
