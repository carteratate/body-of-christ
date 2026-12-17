import { ExamplePage } from "@/components/search/ExamplePage";
import { DEFAULT_EXAMPLE_SLUG } from "@/lib/curated-example-slug";
import { ErrorBoundary } from "@/components/common";
import { fetchCuratedExampleOnServer } from "@/lib/curated-example-server";

export const metadata = { title: "TheoCorpus — An Example" };

// Regenerated at most every five minutes, like the API's cache of the example, so the
// passages are in the page itself and "Try an Example" can open it without a second load.
export const revalidate = 300;

// The curated example the landing page's "Try an Example" opens (pre-outreach WS5).
// Rendered in the guest shell; signed-in visitors are sent to /search by the middleware.
export default async function GuestExampleRoute() {
  const example = await fetchCuratedExampleOnServer(DEFAULT_EXAMPLE_SLUG);
  return (
    <ErrorBoundary>
      <ExamplePage initialExample={example} />
    </ErrorBoundary>
  );
}
