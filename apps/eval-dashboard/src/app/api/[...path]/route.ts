// GET-only proxy from the browser to the Python read API, which stays on 127.0.0.1.
// Nothing else is reachable: the read API offers only GET routes under /api.
import { API_URL } from "@/lib/api";

export const dynamic = "force-dynamic";

export async function GET(req: Request, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const url = new URL(req.url);
  const target = `${API_URL}/api/${path.map(encodeURIComponent).join("/")}${url.search}`;
  try {
    const res = await fetch(target, { cache: "no-store" });
    return new Response(await res.text(), {
      status: res.status,
      headers: { "content-type": res.headers.get("content-type") ?? "application/json" },
    });
  } catch {
    return Response.json({ detail: `The read API is not answering at ${API_URL}` }, { status: 503 });
  }
}
