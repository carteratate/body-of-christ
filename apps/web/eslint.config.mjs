import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

// The app's architecture rules. Each message says what to do instead, so the rule needs
// no prose elsewhere; src/lib/architecture-lint.test.ts proves each one still fires.
const env = (name) =>
  `MemberExpression[object.object.name='process'][object.property.name='env'][property.name=${name}]`;

const PUBLIC_API_URL = {
  selector: env("'NEXT_PUBLIC_API_URL'"),
  message: "NEXT_PUBLIC_API_URL only feeds the CSP header in next.config.ts. Call the API through src/lib/api.ts, whose relative /v1 paths reach the proxy.",
};
const SERVER_API = {
  selector: env("/^(API_URL|INTERNAL_API_SECRET)$/"),
  message: "Only the /v1 proxy, curated-example-server.ts and public-library/source.ts may know the API host. Call the API through src/lib/api.ts.",
};
const SERVICE_KEY = {
  selector: env("/SERVICE_ROLE|SERVICE_KEY/"),
  message: "The Supabase service role key must never be in the frontend.",
};
const DATABASE = {
  selector: "CallExpression[callee.object.name=/supabase/i][callee.property.name=/^(from|rpc|schema)$/]",
  message: "The frontend never talks to the database: Supabase is for auth only. Add a FastAPI endpoint.",
};
const FONT = {
  selector: "Property[key.name='fontFamily'][value.value=/judson|cinzel/i], Literal[value=/cinzel/i]",
  message: "Use the font-brand class (Judson). Cinzel was removed.",
};
const SCORE_SORT = {
  selector: "CallExpression[callee.property.name=/^(sort|toSorted)$/] BinaryExpression[left.property.name='reranker_score']",
  message: "The API picks the order of results, and it need not follow reranker_score. Never re-sort by it.",
};
const LOST_FOCUS = "/^(?=.*outline-none)(?!.*focus(-visible|-within)?:(ring|border|outline-(?!none)|shadow|underline|bg)).*$/s";
const FOCUS = {
  selector: `Literal[value=${LOST_FOCUS}], TemplateElement[value.raw=${LOST_FOCUS}]`,
  message: "outline-none hides where the keyboard is. Add a visible replacement in the same class string, such as focus-visible:ring-2 focus-visible:ring-brand-accent.",
};
const HEX = {
  selector: "Literal[value=/^#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$/i]",
  message: "No hardcoded hex in components: use a brand-* class, var(--color-collection-*) or lib/collections.",
};
const PAGE_LIFECYCLE = {
  selector: "NewExpression[callee.name='AbortController'], CallExpression[callee.name=/^(setTimeout|setInterval)$/]",
  message: "src/lib/search-experience owns the search lifecycle and LoadingAnimation its timing; SearchPage only renders snapshots and sends commands.",
};
const EVERYWHERE = [PUBLIC_API_URL, SERVICE_KEY, DATABASE, FONT, SCORE_SORT, FOCUS];

const FETCH = { name: "fetch", message: "HTTP calls live in src/lib/api.ts." };
const DECODERS = ["TextDecoder", "EventSource"].map((name) => ({
  name, message: "src/lib/search-stream.ts is the only search stream decoder: add the event or field there.",
}));

const TESTS = ["src/**/*.test.{ts,tsx}"];

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    files: ["src/**/*.{ts,tsx}"],
    ignores: TESTS,
    rules: {
      "no-restricted-syntax": ["error", ...EVERYWHERE, SERVER_API],
      "no-restricted-globals": ["error", FETCH, ...DECODERS],
      "no-restricted-imports": ["error", {
        patterns: [{
          group: ["pg", "postgres", "drizzle-orm*", "@prisma/*", "kysely", "@qdrant/*", "@vercel/postgres", "@neondatabase/*"],
          message: "No database client in the frontend: all data goes through FastAPI.",
        }],
      }],
    },
  },
  {
    files: ["src/components/**/*.{ts,tsx}"],
    ignores: TESTS,
    rules: { "no-restricted-syntax": ["error", ...EVERYWHERE, SERVER_API, HEX] },
  },
  {
    files: ["src/components/search/SearchPage.tsx"],
    rules: { "no-restricted-syntax": ["error", ...EVERYWHERE, SERVER_API, HEX, PAGE_LIFECYCLE] },
  },
  {
    // The server-side callers of the API.
    files: ["src/app/v1/**/route.ts", "src/lib/curated-example-server.ts", "src/lib/public-library/source.ts"],
    rules: {
      "no-restricted-syntax": ["error", ...EVERYWHERE],
      "no-restricted-globals": ["error", ...DECODERS],
    },
  },
  {
    // api.ts also decodes /evaluate/explain, a different protocol from the search stream.
    files: ["src/lib/api.ts"],
    rules: { "no-restricted-globals": "off" },
  },
  {
    files: ["src/lib/search-stream.ts"],
    rules: { "no-restricted-globals": ["error", FETCH] },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
]);

export default eslintConfig;
