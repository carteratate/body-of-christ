// @vitest-environment jsdom

import { expect, it, vi } from "vitest";

const bodies = vi.hoisted(() => {
  globalThis.fetch = (async () => new Response("{}", { status: 200 })) as typeof fetch;
  return [] as Record<string, unknown>[];
});

import posthog from "posthog-js/dist/module.slim";
import { capturePageview, initAnalytics } from "./analytics";

// The real SDK, started as the site starts it.
it("names the page a visit opened on, though PostHog starts on a later one", async () => {
  vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_start");
  Object.defineProperty(navigator, "userAgent", { value: "Mozilla/5.0 (X11; Linux x86_64) Chrome/140.0 Safari/537.36", configurable: true });
  const state = vi.spyOn(document, "readyState", "get").mockReturnValue("interactive");
  window.history.replaceState(null, "", "/");
  initAnalytics();
  capturePageview("/");
  window.history.replaceState(null, "", "/search/guest");
  capturePageview("/search/guest");
  posthog.on("eventCaptured", (event) => bodies.push(event.properties));
  state.mockRestore();
  window.dispatchEvent(new Event("load"));
  await vi.waitFor(() => expect(bodies).toHaveLength(2), { timeout: 4000 });
  expect(bodies.map((body) => body.$pathname)).toEqual(["/", "/search/guest"]);
  expect(bodies.map((body) => body.$session_entry_pathname)).toEqual(["/", "/"]);
  vi.unstubAllEnvs();
});
