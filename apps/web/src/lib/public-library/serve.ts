import type { GetServerSidePropsContext, GetServerSidePropsResult } from "next";
import { LibraryUnavailable, PAGE_SECONDS } from "./source";

/** What a book page shows when it has no book: "missing" (404) or "unavailable" (503). */
export type Problem = { problem: "missing" | "unavailable" };
export type Served<T> = T | Problem;

/** A page, a new address for it, or null for a page that does not exist. */
export type Answer<T> = { page: T } | { moved: string } | null;

/** Inside the pages' `maxDuration` (60 s), so that the 503 for a slow API is ours. */
const PAGE_MS = 50_000;

function inTime<T>(work: Promise<T>): Promise<T> {
  let timer: ReturnType<typeof setTimeout>;
  const limit = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new LibraryUnavailable("too slow")), PAGE_MS);
  });
  return Promise.race([work, limit]).finally(() => clearTimeout(timer));
}

/**
 * Answers a request with its true status, which is why these pages are in `pages/`: an
 * App Router page can answer 404 but never 503, and it keeps a page it once built after
 * the document has closed. Here nothing is kept past `PAGE_SECONDS`, and a failure is
 * never kept at all.
 */
export async function serve<T extends object>(
  { req, res }: Pick<GetServerSidePropsContext, "req" | "res">,
  load: () => Promise<Answer<T>>,
): Promise<GetServerSidePropsResult<Served<T>>> {
  const keep = `public, max-age=0, s-maxage=${PAGE_SECONDS}`;
  try {
    // The page's data on its own, which its links fetch to change chapter without a reload.
    // Under the same rule, but not a page for Google to list.
    if (req.url?.startsWith("/_next/data/")) res.setHeader("X-Robots-Tag", "noindex");
    const answer = await inTime(load());
    if (answer && "moved" in answer) {
      res.setHeader("Cache-Control", keep);
      return { redirect: { destination: answer.moved, statusCode: 308 } };
    }
    if (answer) {
      res.setHeader("Cache-Control", keep);
      return { props: answer.page };
    }
    res.statusCode = 404;
    res.setHeader("Cache-Control", "no-store");
    return { props: { problem: "missing" } };
  } catch (error) {
    // A bug must not read as "this page is gone" either.
    if (!(error instanceof LibraryUnavailable)) console.error("public page failed", error);
    res.statusCode = 503;
    res.setHeader("Cache-Control", "no-store");
    res.setHeader("Retry-After", "300");
    return { props: { problem: "unavailable" } };
  }
}
