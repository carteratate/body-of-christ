// @vitest-environment jsdom

import posthog from "posthog-js";
import { describe, expect, it, vi } from "vitest";

import { analyticsConfig, beforeSend } from "./analytics";

// The real SDK, with our configuration and allowlist, so what it adds on its own
// (session-entry fields, search keywords, ad parameters) is checked as it leaves.
describe("outgoing payloads from the real posthog-js", () => {
  it("leave with allowlisted events and properties only", () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 200 })));
    Object.defineProperty(document, "referrer", { value: "https://www.google.com/search?q=is+despair+a+sin", configurable: true });
    window.history.replaceState(null, "", "/reader/guest/sample%40example.test?ph_keyword=private+words&oppref=x&bfcid=y&gclid=z&utm_source=news&anchor=p1");

    const sent: { event: string; properties: Record<string, unknown>; $set?: unknown; $set_once?: unknown }[] = [];
    const instance = posthog.init("phc_test", {
      ...analyticsConfig(),
      opt_out_useragent_filter: true,
      advanced_disable_flags: true,
      disable_external_dependency_loading: true,
      request_batching: false,
      before_send: [beforeSend, (result) => {
        if (result) sent.push(JSON.parse(JSON.stringify(result)));
        return result;
      }],
    }, "sdk-test")!;

    instance.register({ internal: false, campaign: "fr-mike" });
    instance.capture("$pageview", { $current_url: "/reader/guest/[id]" });
    instance.capture("passage_copied", { audience: "guest", collection: "bible", text: "In the beginning" });
    instance.capture("$autocapture", { $elements: [] });
    instance.capture("$exception", { $exception_message: "x" });

    expect(sent.map((event) => event.event)).toEqual(["$pageview", "passage_copied"]);
    const allowed = new Set([
      "token", "distinct_id", "$device_id", "$session_id", "$window_id", "$pageview_id",
      "$insert_id", "$time", "$lib", "$lib_version", "$is_identified", "$process_person_profile",
      "$browser", "$browser_version", "$os", "$os_version", "$device_type",
      "$screen_height", "$screen_width", "$viewport_height", "$viewport_width",
      "$host", "$referring_domain", "$session_entry_referring_domain",
      "$current_url", "$pathname", "$session_entry_pathname",
      "internal", "campaign", "audience", "collection",
    ]);
    for (const event of sent) {
      for (const key of Object.keys(event.properties)) expect(allowed, `${event.event}: ${key}`).toContain(key);
      expect(event.$set).toBeUndefined();
      expect(event.$set_once).toBeUndefined();
    }
    const text = JSON.stringify(sent);
    for (const leak of ["private", "despair", "sample", "%40", "oppref", "bfcid", "gclid", "news", "anchor", "In the beginning"]) {
      expect(text, leak).not.toContain(leak);
    }
    expect(sent[0].properties).toMatchObject({ $current_url: "/reader/guest/[id]", internal: false, campaign: "fr-mike" });
    expect(sent[1].properties).toMatchObject({ audience: "guest", collection: "bible", $pathname: "/reader/guest/[id]" });
    vi.unstubAllGlobals();
  });
});
