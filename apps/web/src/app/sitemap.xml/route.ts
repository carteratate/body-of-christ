import { sitemapIndex, sitemapResponse } from "@/lib/public-library/sitemap";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return sitemapResponse(sitemapIndex);
}
