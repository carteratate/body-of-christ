import { SourcesPage } from "@/components/sources/SourcesPage";
import { ErrorBoundary } from "@/components/common";

export const metadata = { title: "Library — TheoCorpus" };

// The public Library (pre-outreach sprint, workstream 2): the catalogue for a visitor
// without an account. GuestShell loads it from /v1/library.
export default function GuestSourcesRoute() {
  return (
    <ErrorBoundary>
      <SourcesPage isGuest />
    </ErrorBoundary>
  );
}
