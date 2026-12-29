import { ESLint } from "eslint";
import { describe, expect, it } from "vitest";

// Each architecture rule in eslint.config.mjs fires on the mistake it is for, and leaves
// the module that owns the concern alone.
const eslint = new ESLint();
const PAGE = "src/components/search/SearchPage.tsx";
const CARD = "src/components/search/ChunkCard.tsx";
const LIB = "src/lib/example.ts";

async function restricted(code: string, filePath: string): Promise<string[]> {
  const [result] = await eslint.lintText(code, { filePath });
  return result.messages.flatMap((m) => (m.ruleId?.startsWith("no-restricted-") ? [m.message] : []));
}

const REFUSED: [string, string, string][] = [
  ["routing by the public API URL", LIB, "export const a = process.env.NEXT_PUBLIC_API_URL;"],
  ["the API host outside the proxy", LIB, "export const a = process.env.API_URL;"],
  ["the service role key", "src/lib/api.ts", "export const a = process.env.SUPABASE_SERVICE_ROLE_KEY;"],
  ["a query through Supabase", CARD, "export const a = (supabase: any) => supabase.from('documents');"],
  ["a database client", LIB, "import { Pool } from 'pg'; export const a = new Pool();"],
  ["a fetch in a component", CARD, "export const a = () => fetch('/v1/me');"],
  ["a second stream decoder", CARD, "export const a = new TextDecoder();"],
  ["hex in a component", CARD, "export const a = { color: '#C4972A' };"],
  ["the brand font inline", CARD, "export const a = { fontFamily: 'Judson, serif' };"],
  ["re-sorting results", LIB, "export const a = (r: any[]) => r.sort((x, y) => y.reranker_score - x.reranker_score);"],
  ["a hidden focus outline", CARD, "export const a = 'p-1 focus:outline-none text-sm';"],
  ["a hidden focus outline in a template", CARD, "export const a = (b: string) => `outline-none ${b}`;"],
  ["an abort controller in the page", PAGE, "export const a = new AbortController();"],
  ["a timer in the page", PAGE, "setTimeout(() => {}, 100);"],
];

const ALLOWED: [string, string, string][] = [
  ["the proxy's host and fetch", "src/app/v1/[...path]/route.ts", "export const a = () => fetch(process.env.API_URL!);"],
  ["the public pages' host and fetch", "src/lib/public-library/source.ts", "export const a = () => fetch(process.env.API_URL!);"],
  ["api.ts's fetch", "src/lib/api.ts", "export const a = () => fetch('/v1/me');"],
  ["the decoder", "src/lib/search-stream.ts", "export const a = new TextDecoder();"],
  ["Array.from", CARD, "export const a = Array.from([1]);"],
  ["a replaced focus outline", CARD, "export const a = 'focus-visible:outline-none focus-visible:ring-2';"],
  ["an issue number", CARD, "export const a = 'issue #265';"],
];

describe("architecture lint", () => {
  it.each(REFUSED)("refuses %s", async (_, file, code) => {
    expect(await restricted(code, file)).toHaveLength(1);
  }, 30_000);
  it.each(ALLOWED)("allows %s", async (_, file, code) => {
    expect(await restricted(code, file)).toEqual([]);
  }, 30_000);
});
