import type { ReactNode } from "react";
import type { TranscriptionNotice } from "@/lib/transcription";

function ScanLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="text-brand-primary underline decoration-brand-accent underline-offset-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
    >
      {children}<span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}

/**
 * The bibliographic details of a work transcribed from a scan by OCR and AI proofreading
 * (Carter, 21 Dec 2026): the edition, how the text was made, and the scan to check it by.
 * Shown on the document's overview only, never beside a passage.
 */
export function TranscriptionNote({ notice }: { notice: TranscriptionNotice }) {
  return (
    <section
      aria-labelledby="transcription-heading"
      className="mt-4 space-y-1.5 border-t border-brand-muted/20 pt-3 text-xs leading-relaxed text-brand-muted"
      data-testid="transcription-note"
    >
      <h2 id="transcription-heading" className="font-semibold text-brand-primary">About this text</h2>
      {notice.edition && <p>{notice.edition}</p>}
      <p>
        {notice.text} Readers can consult the <ScanLink href={notice.scanUrl}>original scan</ScanLink> to verify the text.
      </p>
      {notice.suppliedPages.map((page) => (
        <p key={page.text}>
          {page.text}{page.url && <> <ScanLink href={page.url}>See that page</ScanLink>.</>}
        </p>
      ))}
    </section>
  );
}
