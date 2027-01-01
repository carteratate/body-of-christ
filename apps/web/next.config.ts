import type { NextConfig } from "next";
import { EXAMPLE_QUESTION_SLUG, questionPath } from "./src/lib/questions";

const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "";
const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";

const development = process.env.NODE_ENV === "development";
// Vercel's comment toolbar, which it puts on previews only.
const toolbar = process.env.VERCEL_ENV === "preview" ? " https://vercel.live" : "";

// Every script comes from this site. 'unsafe-inline' stays: the pages made at build carry Next's
// own inline scripts, and a nonce would mean drawing each page for each visitor.
const cspDirectives = [
  "default-src 'self'",
  // React's development build turns server errors into stacks with eval.
  `script-src 'self' 'unsafe-inline'${development ? " 'unsafe-eval'" : ""}${toolbar}`,
  ...(toolbar ? [`frame-src 'self'${toolbar}`] : []),
  "object-src 'none'",
  "base-uri 'none'",
  "form-action 'self'",
  // PostHog's US ingestion and asset hosts. posthog-js sends app.posthog.com to
  // us.i.posthog.com itself, so the legacy host alone would block every event.
  `connect-src 'self' https://us.i.posthog.com https://us-assets.i.posthog.com${apiUrl ? ` ${apiUrl}` : ""}${supabaseUrl ? ` ${supabaseUrl}` : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self' https://fonts.googleapis.com https://fonts.gstatic.com",
  "frame-ancestors 'none'",
].join("; ");

const EVERY_ANSWER = [
  { key: "Content-Security-Policy", value: cspDirectives },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // What the site never asks a browser for. Copying a passage needs the clipboard, so not that.
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
];

// Pages that can show or list a document we only have in excerpt (the Library, search, the
// reader, About), and the API's own answers. They work as before for readers;
// this only keeps them out of Google. robots.txt must keep letting Google fetch them, or it
// never sees the header. The public book pages (`/library`) decide for themselves,
// and a question page marks such passages `data-nosnippet`.
export const NOINDEX_PATHS = [
  "/guest", "/search", "/reader", "/sources", "/about", "/feedback", "/history", "/bookmarks",
  "/discover", "/chat", "/settings", "/onboarding-preview",
  "/search-animation-preview", "/v1",
];

// Pages whose address answers differently for a signed-in reader and a guest (the middleware
// decides), and all that shows an account. Vercel keeps one ready-made copy for everyone, but
// a browser must ask each time: a page it kept would come back with Back, someone's history
// on it, after their session has ended.
const ASK_EACH_TIME = ["/", "/login", "/signup", "/update-password", "/questions", ...NOINDEX_PATHS.filter((path) => path !== "/v1")];

// supabase-js brings its database, storage, functions and live-update clients with its sign-in.
const UNUSED_SUPABASE = ["postgrest-js", "storage-js", "functions-js", "realtime-js"];

const nextConfig: NextConfig = {
  turbopack: {
    resolveAlias: Object.fromEntries(UNUSED_SUPABASE.map((name) => [
      `@supabase/${name}`, { browser: "./src/lib/supabase/unused-parts.ts" },
    ])),
  },
  // Without this, `next dev` writes its own apps/web/AGENTS.md whenever an agent runs it.
  agentRules: false,
  // Everyone gets the page's title and description with its first bytes, not only the crawlers
  // this setting is for. Sent afterwards, they are pieces of their own, and React waits at least
  // 300 ms between showing one piece and the next: a question page showed its header and then,
  // on most first visits, nothing more for that long. So nothing a title waits for may be slow:
  // see `soon`. Remove it if `cacheComponents` is ever turned on: there it would also skip every
  // ready-made shell.
  htmlLimitedBots: /./,
  poweredByHeader: false,
  ...(development
    ? // `lenovo` is the home server's Tailscale name. A page opened from a host missing here
      // loads but never becomes interactive: `next dev` refuses it its scripts.
      { allowedDevOrigins: ["127.0.0.1", "lenovo"] }
    : {}),
  // The public book pages have no list of their own: the Library is the one there is. Not
  // permanent, so a browser never keeps it if that changes.
  async redirects() {
    return [
      { source: "/library", destination: "/guest/sources", permanent: false },
      // "Try an Example" before there were question pages.
      { source: "/guest/example", destination: questionPath(EXAMPLE_QUESTION_SLUG), permanent: false },
    ];
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: EVERY_ANSWER,
      },
      ...NOINDEX_PATHS.map((path) => ({
        source: `${path}/:path*`,
        headers: [{ key: "X-Robots-Tag", value: "noindex" }],
      })),
      ...ASK_EACH_TIME.map((path) => ({
        source: path === "/" ? path : `${path}/:path*`,
        headers: [{ key: "Cache-Control", value: "private, no-cache, no-store, max-age=0, must-revalidate" }],
      })),
    ];
  },
};

export default nextConfig;
