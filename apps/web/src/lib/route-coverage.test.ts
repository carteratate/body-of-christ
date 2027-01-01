import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it, vi } from "vitest";
import nextConfig from "../../next.config";
import { COLLECTIONS, UNRELEASED_COLLECTIONS } from "./collections";

vi.mock("@/components/layout/AppShell", () => ({ AppShell: () => null }));
vi.mock("@/components/layout/GuestShell", () => ({ GuestShell: () => null }));

import { AUTHENTICATED_ROUTES } from "../components/layout/AuthenticatedRouteShell";

const at = (path: string) => fileURLToPath(new URL(path, import.meta.url));

// Pages drawn without a shell on purpose.
const BARE = ["/", "/login", "/signup", "/update-password", "/privacy", "/onboarding-preview", "/search-animation-preview"];
// Guest or signed-in frame, by the visitor. Guest prefixes take GuestShell.
const EITHER = ["/questions"];
const GUEST = ["/guest", "/search/guest", "/reader/guest"];

const under = (route: string, prefix: string) => route === prefix || route.startsWith(`${prefix}/`);

describe("every page has a shell", () => {
  const pages = (readdirSync(at("../app"), { recursive: true }) as string[])
    .map((file) => file.replaceAll("\\", "/"))
    .filter((file) => /(^|\/)page\.tsx$/.test(file))
    .map((file) => `/${file.replace(/\/?page\.tsx$/, "")}`);

  it("finds the pages", () => expect(pages).toContain("/search"));

  it.each(pages)("%s", (page) => {
    // A signed-in page missing here renders bare, without AppShell and its context: add it
    // to AUTHENTICATED_ROUTES. A public page goes in BARE.
    const known = BARE.includes(page)
      || [...GUEST, ...EITHER, ...AUTHENTICATED_ROUTES].some((prefix) => under(page, prefix));
    expect(known).toBe(true);
  });
});

describe("what a browser may keep", () => {
  it("asks for every page that shows an account, or answers by who is signed in, each time", async () => {
    // Kept, such a page comes back with Back after the session has ended.
    const kept = (await nextConfig.headers!()).filter(({ headers }) =>
      headers.some(({ key, value }) => key === "Cache-Control" && value.includes("no-store"))).map(({ source }) => source);
    for (const route of [...AUTHENTICATED_ROUTES, ...GUEST, ...EITHER, "/login", "/signup", "/update-password"]) {
      expect(kept.some((source) => under(route, source.replace("/:path*", ""))), route).toBe(true);
    }
    expect(kept).toContain("/");
  });
});

describe("colour tokens", () => {
  const css = readFileSync(at("../app/globals.css"), "utf8");
  const tokens = (block: string) => new Set([...block.matchAll(/(--color-[\w-]+):/g)].map((m) => m[1]));
  const dark = tokens(/@theme \{([\s\S]*?)\n\}/.exec(css)![1]);
  const light = tokens(/\n {2}\[data-theme="light"\] \{([\s\S]*?)\n {2}\}/.exec(css)![1]);
  // The same in both themes: pure black and white, and the collection accents.
  const SHARED = /^--color-(collection-|brand-contrast-(dark|light)$)/;

  it("sets every brand colour in both themes", () => {
    expect([...light].sort()).toEqual([...dark].filter((token) => !SHARED.test(token)).sort());
  });

  it("has one accent per collection, equal to its hex", () => {
    for (const { key, hex } of [...COLLECTIONS, ...UNRELEASED_COLLECTIONS]) {
      expect(css).toMatch(new RegExp(`--color-collection-${key}:\\s*${hex};`, "i"));
    }
  });
});

describe("content security policy", () => {
  it("lets PostHog's US hosts through and never allows eval", async () => {
    const [{ headers }] = await nextConfig.headers!();
    const csp = headers.find((header) => header.key === "Content-Security-Policy")!.value;
    const connect = csp.split("; ").find((directive) => directive.startsWith("connect-src"))!;
    expect(connect).toContain("https://us.i.posthog.com");
    expect(connect).toContain("https://us-assets.i.posthog.com");
    expect(csp).not.toContain("unsafe-eval");
  });
});
