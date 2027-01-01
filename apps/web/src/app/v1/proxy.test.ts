import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetModules();
  delete process.env.API_URL;
  delete process.env.INTERNAL_API_SECRET;
});

describe("Vercel API proxy", () => {
  it("converts the browser user-agent to an app-owned header on the secret hop", async () => {
    process.env.API_URL = "https://api.example";
    process.env.INTERNAL_API_SECRET = "internal";
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 201, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    const { POST } = await import("./[...path]/route");
    const request = new NextRequest("http://localhost/v1/product-feedback", {
      method: "POST",
      headers: {
        authorization: "Bearer token",
        "content-type": "application/json",
        "user-agent": "Mozilla/5.0 Chrome/126.0 sensitive-extra",
      },
      body: "{}",
    });

    await POST(request);

    const forwarded = fetchMock.mock.calls[0][1].headers as Headers;
    expect(forwarded.get("x-theocorpus-user-agent")).toBe("Mozilla/5.0 Chrome/126.0 sensitive-extra");
    expect(forwarded.get("x-internal-secret")).toBe("internal");
  });

  it("lets the browser keep only what the API has marked, and ask about it again", async () => {
    process.env.API_URL = "https://api.example";
    const answers = [
      new Response("{}", { headers: { etag: 'W/"a"' } }),
      new Response(null, { status: 304, headers: { etag: 'W/"a"' } }),
      new Response("{}"),
    ];
    const fetchMock = vi.fn(async () => answers.shift()!);
    vi.stubGlobal("fetch", fetchMock);
    const { GET } = await import("./[...path]/route");
    const ask = (known?: string) => GET(new NextRequest("http://localhost/v1/sources", { headers: known ? { "if-none-match": known } : {} }));

    const first = await ask();
    expect([first.headers.get("etag"), first.headers.get("cache-control")]).toEqual(['W/"a"', "private, no-cache"]);
    const again = await ask('W/"a"');
    expect((fetchMock.mock.calls[1] as unknown as [string, { headers: Headers }])[1].headers.get("if-none-match")).toBe('W/"a"');
    expect([again.status, await again.text()]).toEqual([304, ""]);
    const personal = await ask();
    expect([personal.headers.get("etag"), personal.headers.get("cache-control")]).toEqual([null, "private, no-store"]);
  });
});

describe("where the site's own API requests go", () => {
  const servers: Server[] = [];
  afterEach(() => { servers.splice(0).forEach((server) => server.close()); });

  async function serve(answer: (url: string) => [number, Record<string, string>]): Promise<{ address: string; asked: string[] }> {
    const asked: string[] = [];
    const server = createServer((request, response) => {
      asked.push(request.url!);
      response.writeHead(...answer(request.url!)).end("{}");
    });
    servers.push(server);
    await new Promise<void>((ready) => server.listen(0, "127.0.0.1", ready));
    return { address: `http://127.0.0.1:${(server.address() as AddressInfo).port}`, asked };
  }

  it("is the API's address and nowhere it points to", async () => {
    const elsewhere = await serve(() => [200, {}]);
    const api = await serve((url) => [307, { location: `${elsewhere.address}${url}` }]);
    process.env.API_URL = api.address;
    process.env.INTERNAL_API_SECRET = "internal";

    const { GET, POST } = await import("./[...path]/route");
    for (const answer of [
      await GET(new NextRequest("http://localhost/v1/sources")),
      await POST(new NextRequest("http://localhost/v1/search", { method: "POST", body: "{}" })),
    ]) {
      expect([answer.status, answer.headers.get("location"), await answer.json()]).toEqual([502, null, { detail: "API unavailable" }]);
    }
    const { fetchQuestion, questionSlugs } = await import("@/lib/question-server");
    expect([await fetchQuestion("why-pray"), await questionSlugs()]).toEqual([null, null]);
    const { LibraryUnavailable, openBooks } = await import("@/lib/public-library/source");
    await expect(openBooks()).rejects.toThrow(LibraryUnavailable);

    expect(api.asked).toEqual(["/v1/sources", "/v1/search", "/v1/examples/why-pray", "/v1/questions", "/v1/library"]);
    expect(elsewhere.asked).toEqual([]);
  });
});
