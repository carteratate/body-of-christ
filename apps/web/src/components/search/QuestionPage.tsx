"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import ReactDOM from "react-dom";
import { IntentLink, Toast, useToast } from "@/components/common";
import { QuestionPageSkeleton } from "@/components/common/PageSkeletons";
import { useAppContext } from "@/components/layout/AppContext";
import { useGuestGate } from "@/components/layout/guestGate";
import { addBookmark, getQuestion, recordQuestionVisit, saveFailureMessage, type QuestionContent } from "@/lib/api";
import { trackPassageSaved, trackQuestionSearchStarted, trackQuestionViewed } from "@/lib/analytics";
import { canonicalCollectionKey } from "@/lib/collections";
import { GOLD_LIFT } from "@/lib/lift";
import { passageToSave, withoutPassageToSave } from "@/lib/questions";
import { whenVisited } from "@/lib/whenVisited";
import { ChunkCard } from "./ChunkCard";

/** The title of a page the server could not name. */
const UNNAMED = "TheoCorpus";

type LoadState =
  | { status: "loading" }
  | { status: "ready"; question: QuestionContent }
  | { status: "unavailable" };

/**
 * A question page: a question and the passages chosen for it, drawn with the search page's
 * own result cards. Not a search: it makes no guest session, spends no trial or daily
 * search, and has no scores. The passages come live from the corpus with their stored
 * reasons (`GET /v1/examples/{slug}`), fetched on the server so the page arrives with them.
 * A signed-in reader's visit goes into their history, once per question.
 */
export function QuestionPage({ slug, initialQuestion = null }: {
  slug: string;
  /** The content as the server rendered it; null makes the page load it here. */
  initialQuestion?: QuestionContent | null;
}) {
  return (
    <Suspense fallback={<QuestionPageSkeleton />}>
      <QuestionPageInner key={slug} slug={slug} initialQuestion={initialQuestion} />
    </Suspense>
  );
}

function QuestionPageInner({ slug, initialQuestion }: { slug: string; initialQuestion: QuestionContent | null }) {
  const isGuest = useGuestGate() !== null;
  const [state, setState] = useState<LoadState>(
    initialQuestion ? { status: "ready", question: initialQuestion } : { status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (initialQuestion && attempt === 0) return;
    const controller = new AbortController();
    getQuestion(slug, controller.signal)
      .catch(() => null)
      .then((question) => {
        if (controller.signal.aborted) return;
        setState(question && question.results.length > 0 ? { status: "ready", question } : { status: "unavailable" });
      });
    return () => controller.abort();
  }, [attempt, initialQuestion, slug]);

  const question = state.status === "ready" ? state.question : null;
  const questionId = question?.id ?? null;
  const passageCount = question?.results.length ?? 0;
  const loading = state.status === "loading";
  // The server names the page, unless the question came too late for it.
  const title = question && `${question.question} | TheoCorpus`;
  useEffect(() => {
    if (!title || document.title !== UNNAMED) return;
    document.title = title;
    return () => { if (document.title === title) document.title = UNNAMED; };
  }, [title]);
  useEffect(() => {
    if (loading) return;
    return whenVisited(() => trackQuestionViewed({ questionId, passageCount, isGuest }));
  }, [isGuest, loading, passageCount, questionId]);

  if (loading) return <QuestionPageSkeleton />;

  return (
    <div className="flex flex-1 min-h-0 flex-col">
      <div className="relative flex-1 min-h-0 overflow-y-auto px-4 pt-4 pb-2">
        {question ? (
          <QuestionResults question={question} isGuest={isGuest} />
        ) : (
          <div role="status" className="mx-auto mt-12 max-w-md text-center text-sm text-brand-muted">
            <p>This page is not available right now.</p>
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
            href={isGuest ? "/search/guest" : "/search"}
            onClick={() => trackQuestionSearchStarted({ questionId, isGuest })}
            className={`font-brand inline-flex min-h-12 w-full max-w-sm items-center justify-center rounded-lg bg-brand-accent px-8 text-lg font-semibold text-brand-bg ${GOLD_LIFT} focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent focus-visible:ring-offset-2 focus-visible:ring-offset-brand-bg`}
          >
            <span className="brand-caps-trim">Try Your Own Search</span>
          </IntentLink>
        </div>
      </div>
    </div>
  );
}

function QuestionResults({ question, isGuest }: { question: QuestionContent; isGuest: boolean }) {
  const { token, refreshSearches, setBookmarkForChunk } = useAppContext();
  const { toast, showToast } = useToast();
  // Each once, however often the session renews its token.
  const recorded = useRef(false);
  const saved = useRef(false);

  useEffect(() => {
    if (!token) return;
    return whenVisited(() => {
      if (recorded.current) return;
      recorded.current = true;
      // History is a convenience: a failure here must not disturb the page.
      recordQuestionVisit(token, question.id).then(refreshSearches).catch(() => {});
    });
  }, [question.id, refreshSearches, token]);

  // Back from signing up to save a passage (`signupToSaveHref`). The address loses the
  // request at once, so reloading or sharing the page does not repeat it.
  useEffect(() => {
    const { pathname, search } = window.location;
    const chunkId = passageToSave(search);
    if (!chunkId || saved.current || (!token && !isGuest)) return;
    saved.current = true;
    window.history.replaceState(window.history.state, "", pathname + withoutPassageToSave(search));
    const index = question.results.findIndex((result) => result.chunk_id === chunkId);
    if (!token || index < 0) return;
    addBookmark(token, chunkId)
      .then((bookmark) => {
        setBookmarkForChunk(chunkId, bookmark.id);
        trackPassageSaved({
          collection: canonicalCollectionKey(question.results[index].source.collection),
          rank: index + 1, isGuest: false, example: true,
        });
        showToast("Saved to your passages");
      })
      .catch((error) => showToast(saveFailureMessage(error), "error"));
  }, [isGuest, question.results, setBookmarkForChunk, showToast, token]);

  return (
    <>
      {/* The question, where the search page shows a submitted one. */}
      <div className="mb-4 flex justify-end">
        <h1 className="max-w-[70%] rounded-2xl bg-brand-surface px-4 py-2.5 text-sm font-normal text-brand-primary max-md:max-w-[85%]">
          {question.question}
        </h1>
      </div>
      <div className="space-y-3">
        {question.results.map((result, index) => (
          <ChunkCard
            key={result.chunk_id}
            // No reason stored reads as none, not as one still being written.
            result={{ ...result, explanation: result.explanation ?? "" }}
            index={index}
            searchId={null}
            token={token ?? ""}
            isGuest={isGuest}
            questionSlug={question.slug}
            defaultExpanded={result.chunk_id === question.expanded_chunk_id}
          />
        ))}
      </div>
      {toast.visible && ReactDOM.createPortal(<Toast message={toast.message} type={toast.type} />, document.body)}
    </>
  );
}
