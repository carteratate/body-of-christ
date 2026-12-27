import type { ExampleSlug } from "./analytics";

/** The example the landing page's "Try an Example" opens. A plain module, not a client
 *  one, so the server page (`app/guest/example/page.tsx`) can read it too. */
export const DEFAULT_EXAMPLE_SLUG: ExampleSlug = "why-pray";
