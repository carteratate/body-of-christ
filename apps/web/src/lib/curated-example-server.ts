import type { CuratedExample } from "./api";

/**
 * The curated example fetched on the server, so /guest/example arrives with its passages
 * in the HTML instead of loading them after the page (pre-outreach WS5). It calls the API
 * directly, as the `/v1` proxy does (CLAUDE.md §1): server-side `API_URL` and the
 * internal secret, never from the browser. Not cached here: the API caches the example
 * for five minutes, and a cache here would keep serving an example the API has withdrawn
 * (a 404 does not replace a cached 200). Any failure returns null and the page loads the
 * example in the browser instead (`ExamplePage`).
 */
export async function fetchCuratedExampleOnServer(slug: string): Promise<CuratedExample | null> {
  const apiUrl = process.env.API_URL;
  if (!apiUrl) return null;
  const headers: Record<string, string> = {};
  if (process.env.INTERNAL_API_SECRET) headers["x-internal-secret"] = process.env.INTERNAL_API_SECRET;
  try {
    const res = await fetch(`${apiUrl}/v1/examples/${encodeURIComponent(slug)}`, {
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    if (!res.ok) return null;
    const example = await res.json() as CuratedExample;
    return example.results.length > 0 ? example : null;
  } catch {
    return null;
  }
}
