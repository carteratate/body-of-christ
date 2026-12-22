/** How a work transcribed from a scan was made (`services/api/app/transcription.py`). */
export interface TranscriptionNotice {
  text: string;
  scanUrl: string;
  edition: string | null;
  suppliedPages: { text: string; url: string | null }[];
}

const SCAN = "https://archive.org/";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function scan(value: unknown): string | null {
  const url = text(value);
  return url?.startsWith(SCAN) ? url : null;
}

/** The API's `transcription_notice`, or null when there is none, or it is malformed. */
export function parseTranscriptionNotice(value: unknown): TranscriptionNotice | null {
  if (!isRecord(value)) return null;
  const body = text(value.text);
  const scanUrl = scan(value.scan_url);
  if (!body || !scanUrl) return null;
  const pages = Array.isArray(value.supplied_pages) ? value.supplied_pages : [];
  return {
    text: body,
    scanUrl,
    edition: text(value.edition),
    suppliedPages: pages.flatMap((page) => {
      const line = isRecord(page) ? text(page.text) : null;
      return line && isRecord(page) ? [{ text: line, url: scan(page.url) }] : [];
    }),
  };
}
