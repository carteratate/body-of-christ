import type { QuestionContent } from "./api";

/**
 * The question pages as the server reads them, so a page arrives with its passages in the
 * HTML. It calls the API directly, as the `/v1` proxy does: server-side `API_URL` and the
 * internal secret, never from the browser.
 */
async function read<T>(path: string): Promise<T | null> {
  const apiUrl = process.env.API_URL;
  if (!apiUrl) return null;
  const headers: Record<string, string> = {};
  if (process.env.INTERNAL_API_SECRET) headers["x-internal-secret"] = process.env.INTERNAL_API_SECRET;
  try {
    const res = await fetch(`${apiUrl}${path}`, { headers, cache: "no-store", redirect: "error", signal: AbortSignal.timeout(5000) });
    return res.ok ? await res.json() as T : null;
  } catch {
    return null;
  }
}

/** The page's content, or null when the API has none to give: the page then asks again
 *  from the browser. Not cached here, because the API is (five minutes), and a copy here
 *  would outlive a page it has withdrawn. */
export async function fetchQuestion(slug: string): Promise<QuestionContent | null> {
  const question = await read<QuestionContent>(`/v1/examples/${encodeURIComponent(slug)}`);
  return question && question.results.length > 0 ? question : null;
}

const LIST_MS = 60_000;
// A failure is remembered too, briefly, so an API that is down is not waited for each time.
const FAILED_MS = 5_000;
let list: { at: number; slugs: Promise<string[] | null> } | null = null;

/** The address of every question page, remembered for a minute; null when the API cannot
 *  say. */
export async function questionSlugs(): Promise<string[] | null> {
  if (!list || Date.now() - list.at >= LIST_MS) {
    const entry = {
      at: Date.now(),
      slugs: read<{ questions?: { slug: string }[] }>("/v1/questions")
        .then((body) => (Array.isArray(body?.questions) ? body.questions.map((q) => q.slug) : null)),
    };
    list = entry;
    void entry.slugs.then((slugs) => { if (slugs === null) entry.at = Date.now() - LIST_MS + FAILED_MS; });
  }
  return list.slugs;
}

// Long enough for an API that is well to answer, and the page then comes whole. React holds what
// follows a loading screen back for 300 ms, so one shown sooner would slow every visit.
const PATIENCE_MS = 250;
// Wide on purpose: a reader taken for one of these only waits without a loading screen.
const READS_ONCE = /bot|crawl|spider|slurp|archiver|google|yandex|baidu|sogou|yeti|facebook|whatsapp|slack|telegram|discord|skype|bluesky|cardyb|mastodon|tumblr|vkshare|perplexity|gpt|claude|preview|embed|fetch|lighthouse|python|curl|wget|https?:\/\//i;
/** Set by the middleware when the API has already used up a reader's patience. */
export const API_IS_SLOW = "x-api-is-slow";

/** `answer`, or undefined once a reader should see a loading screen instead. A crawler or a link
 *  preview takes the first answer as the page, so it waits for the real one. So does what does not say
 *  what it is. */
export function soon<T>(answer: Promise<T>, userAgent: string | null, patience = PATIENCE_MS): Promise<T | undefined> {
  if (!userAgent?.startsWith("Mozilla/") || READS_ONCE.test(userAgent)) return answer;
  let timer: ReturnType<typeof setTimeout>;
  const late = new Promise<undefined>((resolve) => { timer = setTimeout(() => resolve(undefined), patience); });
  return Promise.race([answer, late]).finally(() => clearTimeout(timer));
}

/** For tests. */
export function forgetQuestions(): void {
  list = null;
}
