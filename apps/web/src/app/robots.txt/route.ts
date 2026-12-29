import { SITE_URL } from "@/lib/public-library/address";

// Public, so it names nothing we keep out of Google. The pages that must not be listed
// carry a noindex header (next.config.ts), which Google sees only if it may fetch them.
export function GET(): Response {
  return new Response(`User-agent: *\nAllow: /\n\nSitemap: ${SITE_URL}/sitemap.xml\n`, {
    headers: { "content-type": "text/plain; charset=utf-8" },
  });
}
