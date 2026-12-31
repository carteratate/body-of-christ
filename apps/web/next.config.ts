import type { NextConfig } from "next";

const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "";
const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";

// script-src and default-src intentionally omitted: Next.js requires inline scripts
// for hydration (__NEXT_DATA__). Adding 'unsafe-inline' would defeat XSS protection;
// proper nonce-based CSP requires per-request middleware and is deferred.
// The directives below still provide meaningful protection.
const cspDirectives = [
  // PostHog's US ingestion and asset hosts. posthog-js sends app.posthog.com to
  // us.i.posthog.com itself, so the legacy host alone would block every event.
  `connect-src 'self' https://us.i.posthog.com https://us-assets.i.posthog.com${apiUrl ? ` ${apiUrl}` : ""}${supabaseUrl ? ` ${supabaseUrl}` : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self' https://fonts.googleapis.com https://fonts.gstatic.com",
  "frame-ancestors 'none'",
].join("; ");

// Pages that can show or list a document we only have in excerpt (the Library, search, the
// reader, the example, About), and the API's own answers. They work as before for readers;
// this only keeps them out of Google. robots.txt must keep letting Google fetch them, or it
// never sees the header. The public book pages (`/library`) decide for themselves.
export const NOINDEX_PATHS = [
  "/guest", "/search", "/reader", "/sources", "/about", "/feedback", "/history", "/bookmarks",
  "/discover", "/chat", "/settings", "/onboarding-preview",
  "/search-animation-preview", "/v1",
];

const nextConfig: NextConfig = {
  // Without this, `next dev` writes its own apps/web/AGENTS.md whenever an agent runs it.
  agentRules: false,
  ...(process.env.NODE_ENV === "development"
    ? // `lenovo` is the home server's Tailscale name. A page opened from a host missing here
      // loads but never becomes interactive: `next dev` refuses it its scripts.
      { allowedDevOrigins: ["127.0.0.1", "lenovo"] }
    : {}),
  // The public book pages have no list of their own: the Library is the one there is. Not
  // permanent, so a browser never keeps it if that changes.
  async redirects() {
    return [{ source: "/library", destination: "/guest/sources", permanent: false }];
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          {
            key: "Content-Security-Policy",
            value: cspDirectives,
          },
        ],
      },
      ...NOINDEX_PATHS.map((path) => ({
        source: `${path}/:path*`,
        headers: [{ key: "X-Robots-Tag", value: "noindex" }],
      })),
    ];
  },
};

export default nextConfig;
