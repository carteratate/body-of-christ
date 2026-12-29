import { notFound } from "next/navigation";
import { JourneyPreview, type PreviewStart } from "@/components/search/journey/preview/JourneyPreview";

export const metadata = { title: "Search animation — TheoCorpus" };

export default async function SearchAnimationPreviewPage({ searchParams }: { searchParams: Promise<PreviewStart> }) {
  if (process.env.NODE_ENV !== "development") notFound();
  return <JourneyPreview start={await searchParams} />;
}
