import { cache } from "react";
import type { Metadata } from "next";
import { ErrorBoundary } from "@/components/common";
import { QuestionPage } from "@/components/search/QuestionPage";
import { SITE_URL } from "@/lib/public-library/address";
import { fetchQuestion } from "@/lib/question-server";
import { questionPath } from "@/lib/questions";

type Props = { params: Promise<{ slug: string }> };

// Once per request, for the page and its metadata.
const load = cache(fetchQuestion);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const question = await load(slug);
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
// 404 from the middleware: by the time this runs the response has begun, as a 200.
export default async function QuestionRoute({ params }: Props) {
  const { slug } = await params;
  return (
    <ErrorBoundary>
      <QuestionPage slug={slug} initialQuestion={await load(slug)} />
    </ErrorBoundary>
  );
}
