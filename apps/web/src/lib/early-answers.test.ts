// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EARLY_ANSWERS_SCRIPT, takeEarlyAnswer } from "./early-answers";
import { getReadingProgress, getSources } from "./api";

const NAME = EARLY_ANSWERS_SCRIPT.match(/\("([^"]+)"\)$/)![1];
const BOOK = "6223b848-d680-53f9-b781-ecddad91aa39";

function signIn(secondsLeft: number, parts = 1) {
  const session = JSON.stringify({ access_token: "token-1", expires_at: Date.now() / 1000 + secondsLeft, user: { name: "José" } });
  const value = `base64-${Buffer.from(session).toString("base64url")}`;
  const size = Math.ceil(value.length / parts);
  for (let i = 0; i < parts; i += 1) document.cookie = `${NAME}${parts > 1 ? `.${i}` : ""}=${value.slice(i * size, (i + 1) * size)}; path=/`;
}
function open(address: string): string[] {
  window.history.replaceState(null, "", address);
  const ask = vi.fn(async () => new Response('{"sources":[]}'));
  vi.stubGlobal("fetch", ask);
  window.fetch = ask as never;
  (0, eval)(EARLY_ANSWERS_SCRIPT);
  return ask.mock.calls.map((call) => (call as unknown[])[0] as string);
}

describe("what the page's head asks for", () => {
  beforeEach(() => { localStorage.clear(); });
  afterEach(() => {
    vi.unstubAllGlobals();
    delete (window as { __early?: unknown }).__early;
    document.cookie.split("; ").forEach((pair) => { document.cookie = `${pair.split("=")[0]}=; path=/; max-age=0`; });
  });

  it.each([
    ["/sources", ["/v1/sources?metadata=library", "/v1/reading-progress?limit=6", "/v1/preferences"]],
    ["/history", ["/v1/preferences", "/v1/searches"]],
    ["/bookmarks", ["/v1/bookmarks", "/v1/preferences"]],
    [`/reader/${BOOK}`, [`/v1/documents/${BOOK}/toc?contents=top`, `/v1/reading-progress/${BOOK}`, "/v1/preferences"]],
    [`/reader/${BOOK}?chapter=a%2Fb%20c`, [`/v1/documents/${BOOK}/reader?chapter=a%2Fb+c`, "/v1/preferences"]],
    ["/settings", ["/v1/preferences"]],
    ["/questions/why-suffering", ["/v1/preferences"]],
    [`/search?restore=${BOOK}`, ["/v1/preferences", "/v1/searches", `/v1/searches/${BOOK}/results`]],
    ["/reader/any", []],
    ["/guest/sources", []],
    ["/", []],
  ])("on %s", (address, asked) => {
    signIn(3600, 2);
    expect(open(address)).toEqual(asked);
  });

  it("leaves it to the page without a session, near its end, or with a trial to move", () => {
    expect(open("/sources")).toEqual([]);
    signIn(60);
    expect(open("/sources")).toEqual([]);
    signIn(3600);
    localStorage.setItem("tc_guest_session", "guest");
    expect(open("/sources")).toEqual([]);
  });

  it("answers once, and only the same account's request", async () => {
    signIn(3600);
    open("/sources");
    expect(takeEarlyAnswer("/v1/sources?metadata=library", "token-2")).toBeUndefined();
    await expect(getSources("token-1")).resolves.toEqual([]);
    expect(fetch).toHaveBeenCalledTimes(3); // all the script's
    expect(takeEarlyAnswer("/v1/sources?metadata=library", "token-1")).toBeUndefined();
  });

  it.each([[404, 1], [500, 2]])("after a %i is asked %i time(s)", async (status, times) => {
    signIn(3600);
    open(`/reader/${BOOK}`);
    const ask = vi.fn(async () => new Response("{}", { status }));
    vi.stubGlobal("fetch", ask);
    window.fetch = ask as never;
    (0, eval)(EARLY_ANSWERS_SCRIPT);
    await getReadingProgress("token-1", BOOK).catch(() => undefined);
    const asked = (ask.mock.calls as unknown as [string][]).filter(([path]) => path === `/v1/reading-progress/${BOOK}`);
    expect(asked).toHaveLength(times);
  });
});
