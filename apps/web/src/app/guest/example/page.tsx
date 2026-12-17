import { ExamplePage } from "@/components/search/ExamplePage";
import { ErrorBoundary } from "@/components/common";

export const metadata = { title: "TheoCorpus — An Example" };

// The curated example the landing page's "Try an Example" opens (pre-outreach WS5).
// Rendered in the guest shell; signed-in visitors are sent to /search by the middleware.
export default function GuestExampleRoute() {
  return (
    <ErrorBoundary>
      <ExamplePage />
    </ErrorBoundary>
  );
}
