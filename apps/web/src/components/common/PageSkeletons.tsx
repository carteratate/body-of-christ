"use client";

import { Suspense } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { questionSlugOf, SIGNED_IN_SEGMENT } from "@/lib/questions";
import { ReaderMobileStatusHeader } from "@/components/reader/ReaderMobileStatusHeader";

function Pulse({ className }: { className: string }) {
  return <div className={`rounded bg-brand-surface ${className}`} />;
}

function PageFrame({ children, width = "max-w-3xl" }: { children: React.ReactNode; width?: string }) {
  return <div className="h-full overflow-y-auto" aria-busy="true" aria-live="polite"><div className={`mx-auto w-full min-w-0 px-4 py-5 sm:px-6 sm:py-6 ${width}`}><div className="animate-pulse">{children}</div></div></div>;
}

export function SavedPassagesSkeleton() {
  return <PageFrame><h1 className="mb-5 text-2xl font-semibold text-brand-primary">Saved Passages</h1><Pulse className="mb-5 h-12 w-full" /><div className="space-y-3">{[0, 1, 2].map((item) => <Pulse key={item} className="h-44 w-full rounded-lg" />)}</div></PageFrame>;
}

export function HistorySkeleton() {
  return <PageFrame><div className="mb-5"><h1 className="text-2xl font-semibold text-brand-primary">Search History</h1><p className="mt-1 text-sm text-brand-muted">Return to previous questions and their sources.</p></div><Pulse className="mb-6 h-12 w-full" /><HistoryRows /></PageFrame>;
}

function HistoryRows() {
  return <><Pulse className="mb-3 h-3 w-16" /><div className="space-y-2">{[0, 1, 2, 3, 4].map((item) => <Pulse key={item} className="h-12 w-full" />)}</div></>;
}

/** The rows alone, for a page whose heading and search box stay up while it loads. */
export function HistoryRowsSkeleton() {
  return <div className="animate-pulse" aria-busy="true"><span role="status" className="sr-only">Loading searches…</span><HistoryRows /></div>;
}

export function LibrarySkeleton() {
  return <PageFrame><h1 className="mb-1 text-2xl font-semibold text-brand-primary">Library</h1><p className="mb-6 text-sm text-brand-muted">All documents included in the search corpus.</p><Pulse className="mb-3 h-12 w-full" /><Pulse className="mb-7 h-10 w-full" /><section className="mb-8"><h2 className="mb-3 text-base font-semibold text-brand-primary">Continue Reading</h2><div className="grid gap-2 sm:grid-cols-2"><Pulse className="h-20 w-full" /><Pulse className="h-20 w-full" /></div></section><div className="space-y-8">{[0, 1, 2].map((section) => <section key={section} className="space-y-2"><div className="flex items-center gap-3 border-b border-brand-surface pb-2"><Pulse className="h-5 w-28" /><Pulse className="h-4 w-36" /></div>{[0, 1, 2].map((row) => <Pulse key={row} className="h-10 w-full" />)}</section>)}</div></PageFrame>;
}

export function SearchPageSkeleton() {
  return <div className="flex h-full min-h-0 flex-col" aria-busy="true" aria-live="polite"><div className="flex flex-1 flex-col items-center justify-center px-4 py-12 animate-pulse"><Pulse className="mb-7 h-8 w-56" /><div className="grid w-full max-w-2xl grid-cols-2 gap-3 max-sm:grid-cols-1">{[0, 1, 2, 3].map((item) => <Pulse key={item} className="h-[4.5rem] w-full rounded-xl" />)}</div><Pulse className="mt-6 h-11 w-44 rounded-md" /></div><div className="shrink-0 border-t border-brand-surface bg-brand-bg px-4 py-3 pb-4 max-md:pb-[calc(1rem+env(safe-area-inset-bottom))]"><div className="mb-2 flex items-center justify-between gap-3 max-md:flex-col max-md:items-stretch max-md:gap-2 animate-pulse"><div className="flex flex-wrap gap-2">{[0, 1, 2, 3, 4, 5].map((item) => <Pulse key={item} className="h-8 w-24 rounded-full" />)}</div></div><Pulse className="h-12 w-full" /></div></div>;
}

/** Mirrors QuestionPage: the question, three closed cards, the action bar. */
export function QuestionPageSkeleton() {
  return <div className="flex flex-1 min-h-0 flex-col" aria-busy="true" aria-live="polite"><div className="flex-1 min-h-0 px-4 pt-4 pb-2 animate-pulse"><div className="mb-4 flex justify-end"><Pulse className="h-10 w-72 max-w-[85%] rounded-2xl" /></div><div className="space-y-3">{[0, 1, 2].map((item) => <Pulse key={item} className="h-[96px] w-full rounded-lg sm:h-[68px]" />)}</div></div><div className="shrink-0 border-t border-brand-surface bg-brand-bg px-4 pt-3 pb-4 max-md:pb-[calc(1rem+env(safe-area-inset-bottom))]"><Pulse className="mx-auto h-12 w-full max-w-sm rounded-lg" /></div></div>;
}

export function ReaderOverviewSkeleton() {
  return <div className="flex h-full flex-col bg-brand-bg" aria-busy="true" aria-live="polite"><ReaderMobileStatusHeader /><div className="mx-auto w-full max-w-3xl flex-1 space-y-4 px-4 py-6 sm:px-6 animate-pulse"><Pulse className="h-5 w-24" /><Pulse className="h-10 w-2/3" /><Pulse className="h-24 w-full" /><div className="grid grid-cols-2 gap-2 sm:grid-cols-3">{[0, 1, 2, 3, 4, 5].map((item) => <Pulse key={item} className="h-12 w-full" />)}</div></div></div>;
}

/** The chapter's text alone, where the reader's controls stay up while it loads. */
export function ChapterTextSkeleton() {
  return <div className="mx-auto w-full max-w-3xl flex-1 space-y-5 overflow-y-auto px-4 py-6 sm:px-6 animate-pulse"><Pulse className="h-7 w-2/3" />{[0, 1, 2, 3, 4].map((item) => <Pulse key={item} className="h-24 w-full" />)}</div>;
}

export function ReaderChapterSkeleton() {
  return <div className="flex h-full flex-col" aria-busy="true" aria-live="polite"><header className="border-b border-brand-surface bg-brand-bg px-2 py-2 sm:px-4 animate-pulse"><ReaderMobileStatusHeader embedded /><div className="mt-1 flex min-h-10 flex-wrap items-center gap-2 md:mt-0 md:flex-nowrap"><div className="min-w-0 basis-full px-1 md:max-w-[18rem] md:basis-auto md:shrink"><Pulse className="h-4 w-48" /><Pulse className="mt-1 h-3 w-32" /></div><Pulse className="h-9 w-24" /><Pulse className="h-9 w-32" /><Pulse className="ml-auto h-10 w-10" /></div><div className="mt-1 flex items-center justify-between gap-2 border-t border-brand-surface pt-2"><Pulse className="h-9 w-24" /><Pulse className="h-9 w-20" /></div></header><ChapterTextSkeleton /></div>;
}

export function ReaderPageSkeleton() {
  const searchParams = useSearchParams();
  return searchParams.get("chapter") || searchParams.get("anchor") ? <ReaderChapterSkeleton /> : <ReaderOverviewSkeleton />;
}

function SourceGuideSkeleton() {
  return <PageFrame><h1 className="mb-6 text-2xl font-semibold text-brand-primary">Source Guide</h1><Pulse className="h-12 w-full" /><Pulse className="mt-4 h-11 w-28" /><Pulse className="mt-6 h-32 w-full rounded-lg" /></PageFrame>;
}

export function SettingsPageSkeleton() {
  return <div className="max-w-lg p-6 animate-pulse" aria-busy="true" aria-live="polite"><div className="mb-6 flex items-center gap-2"><Pulse className="h-5 w-5" /><h1 className="text-xl font-semibold text-brand-primary">Settings</h1></div>{["h-24", "h-20", "h-20"].map((height, item) => <Pulse key={item} className={`${item ? "mt-4" : ""} ${height} w-full rounded-lg`} />)}</div>;
}

function FeedbackPageSkeleton() {
  return <PageFrame width="max-w-2xl"><h1 className="text-2xl font-semibold text-brand-primary">Feedback &amp; bug reports</h1><Pulse className="mt-2 h-10 w-full" /><div className="mt-7 space-y-6"><Pulse className="h-5 w-52" /><div className="grid gap-2 sm:grid-cols-2">{[0, 1, 2, 3].map((item) => <Pulse key={item} className="h-[4.5rem] w-full" />)}</div><Pulse className="h-5 w-20" /><Pulse className="h-52 w-full" /><Pulse className="h-16 w-full" /><Pulse className="h-11 w-36" /></div></PageFrame>;
}

function AboutPageSkeleton() {
  return <div className="h-full overflow-y-auto" aria-busy="true" aria-live="polite"><div className="mx-auto w-full max-w-3xl px-6 py-6 animate-pulse"><h1 className="mb-4 text-2xl font-semibold text-brand-primary">About</h1><section className="mb-10"><Pulse className="mb-3 h-6 w-full" /><Pulse className="h-24 w-full" /></section><section><Pulse className="mb-3 h-6 w-full" /><div className="space-y-3">{Array.from({ length: 10 }).map((_, item) => <Pulse key={item} className="h-28 w-full" />)}</div></section></div></div>;
}

function AuthPageSkeleton({ signUp = false }: { signUp?: boolean }) {
  return <div className="flex min-h-full items-center justify-center bg-brand-bg px-4 py-8" aria-busy="true" aria-live="polite"><div className="w-full max-w-sm animate-pulse"><div className="mb-8 text-center"><h1 className="text-3xl font-semibold text-brand-accent">TheoCorpus</h1><Pulse className="mx-auto mt-2 h-4 w-64" /></div><div className="rounded-xl border border-brand-surface bg-brand-surface p-6"><h2 className="text-center text-lg font-semibold text-brand-primary">{signUp ? "Create an account" : "Sign in"}</h2><div className="mt-4 space-y-4"><Pulse className="h-16 w-full" /><Pulse className="h-16 w-full" />{signUp && <Pulse className="h-16 w-full" />}<Pulse className="h-11 w-full" /></div></div></div></div>;
}

export function PasswordResetSkeleton({ note }: { note?: string }) {
  return <div className="flex min-h-full items-center justify-center bg-brand-bg px-4" aria-busy="true" aria-live="polite"><div className="w-full max-w-sm animate-pulse"><div className="mb-8 text-center"><h1 className="text-3xl font-semibold text-brand-accent">TheoCorpus</h1>{note ? <p className="mt-2 text-sm text-brand-muted">{note}</p> : <Pulse className="mx-auto mt-2 h-4 w-44" />}</div><Pulse className="h-64 w-full rounded-xl" /></div></div>;
}

function PrivacyPageSkeleton() {
  return <div className="min-h-full bg-brand-bg" aria-busy="true" aria-live="polite"><div className="mx-auto w-full max-w-3xl px-6 py-8 animate-pulse"><Pulse className="h-5 w-28" /><h1 className="mb-1 mt-4 text-2xl font-semibold text-brand-primary">Privacy Policy</h1><Pulse className="mb-8 mt-1 h-4 w-48" /><Pulse className="mb-10 h-56 w-full rounded-xl" />{[0, 1, 2].map((item) => <div key={item} className="mb-8"><Pulse className="mb-3 h-4 w-32" /><Pulse className="h-24 w-full" /></div>)}</div></div>;
}

function LandingPageSkeleton() {
  // Mirrors LandingPage's layout so the page does not shift when it loads.
  return <div className="flex min-h-full flex-col items-center bg-brand-bg px-6 pt-8 pb-6 sm:pt-16" aria-busy="true" aria-live="polite"><div className="flex w-full max-w-2xl flex-1 animate-pulse flex-col justify-center"><Pulse className="mx-auto mb-4 h-20 w-20 rounded-lg sm:mb-6 sm:h-32 sm:w-32" /><h1 className="font-brand mb-8 text-center font-semibold leading-tight text-brand-accent sm:mb-10" style={{ fontSize: "clamp(2.5rem, 8vw, 5rem)" }}>TheoCorpus</h1><div className="mb-8 space-y-[11px] sm:mb-12"><Pulse className="mx-auto h-[18px] w-full" /><Pulse className="mx-auto h-[18px] w-full" /><Pulse className="mx-auto h-[18px] w-full" /><Pulse className="mx-auto h-[18px] w-full sm:hidden" /><Pulse className="mx-auto h-[18px] w-full sm:hidden" /><Pulse className="mx-auto h-[18px] w-full sm:hidden" /><Pulse className="mx-auto h-[18px] w-full hidden max-[359px]:block" /><Pulse className="mx-auto h-[18px] w-full hidden max-[359px]:block" /><Pulse className="mx-auto h-[18px] w-2/3" /></div><Pulse className="mx-auto h-13 w-48 rounded-lg" /><div className="mt-3 h-11" /></div><div className="mt-10 h-4 sm:mt-16" /></div>;
}

/** The loading screen of the page at `href`, or of the one open now. */
export function DestinationPageSkeleton({ href }: { href?: string }) {
  const here = usePathname();
  const [pathname, search = ""] = (href ?? here).split("?", 2);
  if (pathname.startsWith("/sources") || pathname === "/guest/sources") return <LibrarySkeleton />;
  if (pathname.startsWith("/bookmarks")) return <SavedPassagesSkeleton />;
  if (pathname.startsWith("/history")) return <HistorySkeleton />;
  if (pathname.startsWith("/reader") && href !== undefined) return /(^|&)(chapter|anchor)=/.test(search) ? <ReaderChapterSkeleton /> : <ReaderOverviewSkeleton />;
  if (pathname.startsWith("/library/")) return pathname.split("/").length > 3 ? <ReaderChapterSkeleton /> : <ReaderOverviewSkeleton />;
  if (pathname.startsWith("/reader")) return <Suspense fallback={<ReaderOverviewSkeleton />}><ReaderPageSkeleton /></Suspense>;
  if (pathname.startsWith("/search") || pathname === "/chat") return <SearchPageSkeleton />;
  if (pathname.startsWith("/settings")) return <SettingsPageSkeleton />;
  if (pathname.startsWith("/discover")) return <SourceGuideSkeleton />;
  if (pathname.startsWith("/feedback")) return <FeedbackPageSkeleton />;
  if (pathname.startsWith("/about")) return <AboutPageSkeleton />;
  if (pathname === "/guest/about" || pathname === "/guest/about/sources") return <AboutPageSkeleton />;
  if (pathname === "/guest/feedback") return <FeedbackPageSkeleton />;
  if (questionSlugOf(pathname.replace(`/${SIGNED_IN_SEGMENT}`, ""))) return <QuestionPageSkeleton />;
  if (pathname === "/login") return <AuthPageSkeleton />;
  if (pathname === "/signup") return <AuthPageSkeleton signUp />;
  if (pathname === "/privacy") return <PrivacyPageSkeleton />;
  if (pathname === "/update-password") return <PasswordResetSkeleton />;
  return <LandingPageSkeleton />;
}
