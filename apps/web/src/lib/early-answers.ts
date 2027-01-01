// What a signed-in page needs from the API, asked for while its code is still arriving.
//
// A page is the same file for everyone, so its first bytes cannot hold an account's data. Its
// code asks for that once it has arrived, run and read the session. This script, in every
// page's head, reads the session cookie itself and asks beside the code; `takeEarlyAnswer` hands the
// answer to the first request for the same address with the same token. Anything else (no
// session, one about to be renewed, a trial still to be moved into the account, a failure)
// leaves the page to ask as it always did.

/** Past this age of the page an answer not yet used is out of date. */
const USABLE_MS = 15_000;

interface Early {
  token: string;
  answers: Record<string, Promise<Response | undefined>>;
}

/** The cookie Supabase's browser client keeps the session in. */
const COOKIE = `sb-${new URL(process.env.NEXT_PUBLIC_SUPABASE_URL || "http://localhost").hostname.split(".")[0]}-auth-token`;

/* eslint-disable no-var -- written out as it is, for any browser */
function early(cookie: string) {
  try {
    if (localStorage.getItem("tc_guest_session")) return;
    var at = location.pathname, query = new URLSearchParams(location.search), id = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}";
    var book = new RegExp("^/reader/(" + id + ")$").exec(at), restore = query.get("restore") || "", wanted: string[] = [];
    // Every signed-in page opens in the account's theme, so each waits for its preferences.
    if (at === "/sources") wanted = ["/v1/sources?metadata=library", "/v1/reading-progress?limit=6", "/v1/preferences"];
    else if (at === "/bookmarks") wanted = ["/v1/bookmarks", "/v1/preferences"];
    else if (at === "/history" || at === "/search") wanted = ["/v1/preferences", "/v1/searches"];
    else if (at === "/settings" || at === "/about" || at === "/feedback" || /^\/questions\/./.test(at)) wanted = ["/v1/preferences"];
    else if (book) {
      var place = query.get("anchor") ? "anchor" : query.get("chapter") ? "chapter" : "", url = "/v1/documents/" + book[1];
      wanted = place
        ? [url + "/reader?" + new URLSearchParams([[place, query.get(place) as string]]), "/v1/preferences"]
        : [url + "/toc?contents=top", "/v1/reading-progress/" + book[1], "/v1/preferences"];
    }
    if (at === "/search" && new RegExp("^" + id + "$", "i").test(restore)) wanted.push("/v1/searches/" + restore + "/results");
    if (!wanted.length) return;
    var parts: Record<string, string> = {};
    document.cookie.split("; ").forEach(function (pair) { var cut = pair.indexOf("="); parts[pair.slice(0, cut)] = decodeURIComponent(pair.slice(cut + 1)); });
    var value = parts[cookie] || "";
    for (var i = 0; !parts[cookie] && parts[cookie + "." + i]; i++) value += parts[cookie + "." + i];
    if (value.slice(0, 7) === "base64-") value = atob(value.slice(7).replace(/-/g, "+").replace(/_/g, "/"));
    var session = JSON.parse(value);
    // Supabase renews one with less than 90 s left before it is used.
    if (session.expires_at * 1000 - Date.now() < 120000) return;
    var answers: Early["answers"] = {};
    wanted.forEach(function (path) {
      answers[path] = window.fetch(path, { headers: { Authorization: "Bearer " + session.access_token } }).catch(function () { return undefined; });
    });
    (window as unknown as { __early?: Early }).__early = { token: session.access_token, answers: answers };
  } catch {}
}
/* eslint-enable no-var */

export const EARLY_ANSWERS_SCRIPT = `(${early.toString()})(${JSON.stringify(COOKIE)})`;

/** The head script's answer to this request, if it made the same one with the same token. */
export function takeEarlyAnswer(path: string, token: string): Promise<Response | undefined> | undefined {
  const page = globalThis as typeof globalThis & { __early?: Early };
  const answer = page.__early?.token === token ? page.__early.answers[path] : undefined;
  if (!answer) return undefined;
  delete page.__early!.answers[path]; // once: a later request wants today's answer
  return performance.now() < USABLE_MS ? answer : undefined;
}
