import { SourcesPage } from "@/components/sources/SourcesPage";
import { ErrorBoundary } from "@/components/common";
import { EARLY_LIBRARY_SCRIPT } from "@/lib/guest-library";

export const metadata = { title: "Library — TheoCorpus" };

// The public Library (pre-outreach sprint, workstream 2): the catalogue for a visitor
// without an account. GuestShell loads it from /v1/library.
export default function GuestSourcesRoute() {
  return (
    <ErrorBoundary>
      {/* Runs only when the page itself is loaded, not on a move within the site. */}
      <script dangerouslySetInnerHTML={{ __html: EARLY_LIBRARY_SCRIPT }} />
      <SourcesPage isGuest />
    </ErrorBoundary>
  );
}
