import { cache } from "react";
import type { Metadata } from "next";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { ErrorBoundary } from "@/components/common";
import { QuestionPage } from "@/components/search/QuestionPage";
import { SITE_URL } from "@/lib/public-library/address";
import { fetchQuestion, questionSlugs, soon } from "@/lib/question-server";
import { questionPath } from "@/lib/questions";

type Props = { params: Promise<{ slug: string }> };

// Once per request, for the page and its metadata.
const load = cache(fetchQuestion);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  // This holds the page's first bytes back (`htmlLimitedBots`), so it waits only so long. A page
  // that comes later names itself (`QuestionPage`).
  const question = await soon(load(slug), (await headers()).get("user-agent"));
  if (!question) return { title: "TheoCorpus" };
  const url = SITE_URL + questionPath(question.slug);
  const { question: title, description } = question;
  return {
    title: `${title} | TheoCorpus`,
    description,
    alternates: { canonical: url },
    openGraph: {
      siteName: "TheoCorpus", type: "article", title, description, url,
      images: [`${SITE_URL}/icons/theocorpus-512.png`],
    },
    twitter: { card: "summary", title, description },
  };
}

// A public page of chosen passages for one question, inside the guest frame or, for a
// signed-in reader, their own (`AuthenticatedRouteShell`). An address no question has is a
// 404 from the middleware, unless the API was too slow to say: the response has then begun, as
// a 200, and "Page not found" is shown in it.
export default async function QuestionRoute({ params }: Props) {
  const { slug } = await params;
  const question = await load(slug);
  if (!question) {
    const slugs = await questionSlugs();
    if (slugs && !slugs.includes(slug)) notFound();
  }
  return (
    <ErrorBoundary>
      <QuestionPage slug={slug} initialQuestion={question} />
    </ErrorBoundary>
  );
}
