// Reads from the browser, through the GET-only proxy at /api/[...path]. lib/api.ts is the server's.
export async function read<T>(url: string, signal: AbortSignal): Promise<T> {
  const r = await fetch(url, { signal });
  const body = await r.json();
  if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : r.statusText);
  return body as T;
}
