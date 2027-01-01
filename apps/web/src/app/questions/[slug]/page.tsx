import { cache } from "react";
import type { Metadata } from "next";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { ErrorBoundary } from "@/components/common";
import { QuestionPage } from "@/components/search/QuestionPage";
import type { QuestionContent } from "@/lib/api";
import { SITE_URL } from "@/lib/public-library/address";
import { API_IS_SLOW, fetchQuestion, questionSlugs, soon } from "@/lib/question-server";
import { questionPath } from "@/lib/questions";

type Props = { params: Promise<{ slug: string }> };

// Once per request, for the page and its metadata.
const load = cache(fetchQuestion);

// Its question, if that comes in time for the page's first bytes: they are held back for it
// (`htmlLimitedBots`).
const inTime = cache(async (slug: string) => {
  const sent = await headers();
  return soon(load(slug), sent.get("user-agent"), sent.has(API_IS_SLOW) ? 0 : undefined);
});

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const question = await inTime(slug);
  // One that comes later names itself (`LateMetadata`, and the title in `QuestionPage`).
  if (!question) return { title: "TheoCorpus", description: question === undefined ? null : undefined };
  const { url, title, description, image } = facts(question);
  return {
    title: `${title} | TheoCorpus`,
    description,
    alternates: { canonical: url },
    openGraph: { siteName: "TheoCorpus", type: "article", title, description, url, images: [image] },
    twitter: { card: "summary", title, description },
  };
}

function facts({ slug, question, description }: QuestionContent) {
  return { url: SITE_URL + questionPath(slug), title: question, description, image: `${SITE_URL}/icons/theocorpus-512.png` };
}

/** The same, which React moves into the head when the page is already on its way. */
function LateMetadata({ question }: { question: QuestionContent }) {
  const { url, title, description, image } = facts(question);
  return (
    <>
      <meta name="description" content={description} />
      <link rel="canonical" href={url} />
      {Object.entries({ "og:title": title, "og:description": description, "og:url": url, "og:site_name": "TheoCorpus", "og:image": image, "og:type": "article" })
        .map(([property, content]) => <meta key={property} property={property} content={content} />)}
      {Object.entries({ "twitter:card": "summary", "twitter:title": title, "twitter:description": description, "twitter:image": image })
        .map(([name, content]) => <meta key={name} name={name} content={content} />)}
    </>
  );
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
      {question && (await inTime(slug)) === undefined && <LateMetadata question={question} />}
      <QuestionPage slug={slug} initialQuestion={question} />
    </ErrorBoundary>
  );
}
