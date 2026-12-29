import { sitemapFile, sitemapResponse } from "@/lib/public-library/sitemap";

export const dynamic = "force-dynamic";

export async function GET(_request: Request, { params }: { params: Promise<{ file: string }> }): Promise<Response> {
  const { file } = await params;
  return sitemapResponse(() => sitemapFile(file));
}
