import { isUuid } from "./uuid";

/**
 * The public question pages, `/questions/<the question in words>`. Their content is the
 * API's (`services/api/app/curated_examples.json`), so a new page needs nothing here.
 */
export const QUESTIONS_PATH = "/questions";

/** The page "Try an Example" opens, and where `/guest/example` redirects.
 *  `questions.test.ts` keeps it one the API has. */
export const EXAMPLE_QUESTION_SLUG = "why-do-i-need-to-pray-if-god-already-knows-what-i-need";

const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

export function questionPath(slug: string): string {
  return `${QUESTIONS_PATH}/${slug}`;
}

/** Under a question page's path: the same page, drawn from the start in a signed-in reader's
 *  frame. Only the middleware leads there; the address stays the question's own. */
export const SIGNED_IN_SEGMENT = "signed-in";

/** The slug in a question page's path, or null for any other path. */
export function questionSlugOf(pathname: string): string | null {
  const slug = pathname.startsWith(`${QUESTIONS_PATH}/`) ? pathname.slice(QUESTIONS_PATH.length + 1) : "";
  return SLUG.test(slug) ? slug : null;
}

const SAVE_PARAM = "save";

/**
 * Sign-up for a guest who tapped Save on a question page. The page and the passage travel
 * in `next`, through the confirmation email or Google and back, so nothing depends on this
 * browser's storage; the page then saves the passage (`passageToSave`).
 */
export function signupToSaveHref(slug: string, chunkId: string): string {
  return `/signup?next=${encodeURIComponent(`${questionPath(slug)}?${SAVE_PARAM}=${chunkId}`)}`;
}

/** The passage a question page was reopened to save, or null. */
export function passageToSave(search: string): string | null {
  const id = new URLSearchParams(search).get(SAVE_PARAM);
  return id && isUuid(id) ? id : null;
}

/** `search` once the passage has been taken from it. */
export function withoutPassageToSave(search: string): string {
  const params = new URLSearchParams(search);
  params.delete(SAVE_PARAM);
  const rest = params.toString();
  return rest ? `?${rest}` : "";
}

/** Where signing in leads: a question page named by `next`, and otherwise /search. Only
 *  those, rebuilt from their parts, so a link to sign in cannot lead off the site. */
export function afterSignIn(next: string | null): string {
  const [path, search = ""] = (next ?? "").split("?", 2);
  const slug = questionSlugOf(path);
  if (!slug) return "/search";
  const save = passageToSave(search);
  return questionPath(slug) + (save ? `?${SAVE_PARAM}=${save}` : "");
}
