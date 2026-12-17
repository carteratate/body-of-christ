"use client";

import { Suspense, useEffect, useState } from "react";
import { IntentLink } from "@/components/common";
import { ExamplePageSkeleton } from "@/components/common/PageSkeletons";
import { getCuratedExample, type CuratedExample } from "@/lib/api";
import { trackExampleSearchStarted, trackExampleViewed, type ExampleSlug } from "@/lib/analytics";
import { DEFAULT_EXAMPLE_SLUG } from "@/lib/curated-example-slug";
import { GOLD_LIFT } from "@/lib/lift";
import { ChunkCard } from "./ChunkCard";


const OWN_SEARCH_HREF = "/search/guest";

type LoadState =
  | { status: "loading" }
  | { status: "ready"; example: CuratedExample }
  | { status: "unavailable" };

/**
 * A curated example search (pre-outreach WS5, 5C): a fixed question and the passages
 * TheoCorpus chose for it, drawn with the search page's own result cards. Not a search:
 * it makes no guest session or trial, spends no trial search, and writes no history.
 * The passages come live from the corpus (`GET /v1/examples/{slug}`), fetched on the
 * server so the page arrives with them (`app/guest/example/page.tsx`); they carry no
 * scores and no AI explanations. The visitor's own search is one tap away at the
 * bottom, where the search page keeps its search bar.
 */
export function ExamplePage({ slug = DEFAULT_EXAMPLE_SLUG, initialExample = null }: {
  slug?: ExampleSlug;
  /** The example as the server rendered it; null makes the page load it here. */
  initialExample?: CuratedExample | null;
}) {
  return (
    <Suspense fallback={<ExamplePageSkeleton />}>
      <ExamplePageInner slug={slug} initialExample={initialExample} />
    </Suspense>
  );
}

function ExamplePageInner({ slug, initialExample }: { slug: ExampleSlug; initialExample: CuratedExample | null }) {
  const [state, setState] = useState<LoadState>(
    initialExample ? { status: "ready", example: initialExample } : { status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    // Rendered with its passages: count the view once, nothing to load.
    if (initialExample && attempt === 0) {
      trackExampleViewed({ slug, available: true, passageCount: initialExample.results.length });
      return;
    }
    const controller = new AbortController();
    getCuratedExample(slug, controller.signal)
      .then((example) => {
        if (controller.signal.aborted) return;
        if (example && example.results.length > 0) {
          setState({ status: "ready", example });
          trackExampleViewed({ slug, available: true, passageCount: example.results.length });
        } else {
          setState({ status: "unavailable" });
          trackExampleViewed({ slug, available: false, passageCount: 0 });
        }
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setState({ status: "unavailable" });
        trackExampleViewed({ slug, available: false, passageCount: 0 });
      });
    return () => controller.abort();
  }, [slug, attempt, initialExample]);

  if (state.status === "loading") return <ExamplePageSkeleton />;

  return (
    <div className="flex flex-1 min-h-0 flex-col">
      <div className="relative flex-1 min-h-0 overflow-y-auto px-4 pt-4 pb-2">
        {state.status === "ready" ? (
          <ExampleResults example={state.example} />
        ) : (
          <div role="status" className="mx-auto mt-12 max-w-md text-center text-sm text-brand-muted">
            <p>This example is not available right now.</p>
            <button
              type="button"
              onClick={() => { setState({ status: "loading" }); setAttempt((n) => n + 1); }}
              className="mt-3 rounded px-2 py-1 font-medium text-brand-accent hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
            >
              Try again
            </button>
          </div>
        )}
      </div>
      <div className="shrink-0 border-t border-brand-surface bg-brand-bg px-4 pt-3 pb-4 max-md:pb-[calc(1rem+env(safe-area-inset-bottom))]">
        <div className="flex justify-center">
          <IntentLink
            href={OWN_SEARCH_HREF}
            onClick={() => trackExampleSearchStarted(slug)}
            className={`font-brand inline-flex min-h-12 w-full max-w-sm items-center justify-center rounded-lg bg-brand-accent px-8 text-lg font-semibold text-brand-bg ${GOLD_LIFT} focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent focus-visible:ring-offset-2 focus-visible:ring-offset-brand-bg`}
          >
            <span className="brand-caps-trim">Try Your Own Search</span>
          </IntentLink>
        </div>
      </div>
    </div>
  );
}

function ExampleResults({ example }: { example: CuratedExample }) {
  return (
    <>
      <p className="mb-3 text-center text-xs leading-relaxed text-brand-muted">
        <span className="font-semibold uppercase tracking-[0.08em]">{example.label}</span>
        {" · "}Chosen by TheoCorpus, not a live search result. Each passage is the text of its original source.
      </p>
      {/* The searched question, where the search page shows a submitted one. */}
      <div className="mb-4 flex justify-end">
        <h1 className="max-w-[70%] rounded-2xl bg-brand-surface px-4 py-2.5 text-sm font-normal text-brand-primary max-md:max-w-[85%]">
          {example.question}
        </h1>
      </div>
      <div className="space-y-3">
        {example.results.map((result, index) => (
          <ChunkCard
            key={result.chunk_id}
            // No score and no explanation: this is not a ranked retrieval.
            result={{ ...result, reranker_score: null, explanation: "" }}
            index={index}
            searchId={null}
            token=""
            isGuest
            example
            defaultExpanded={result.chunk_id === example.expanded_chunk_id}
          />
        ))}
      </div>
    </>
  );
}
