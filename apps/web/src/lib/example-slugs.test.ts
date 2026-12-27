import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import { EXAMPLE_SLUGS } from "./analytics";

const DEFINITION = fileURLToPath(new URL("../../../../services/api/app/curated_examples.json", import.meta.url));

describe("curated example slugs", () => {
  it("are the API definition's slugs, so analytics can name every example", () => {
    const definition = JSON.parse(readFileSync(DEFINITION, "utf8")) as { examples: { slug: string }[] };
    expect(definition.examples.map((e) => e.slug).sort()).toEqual([...EXAMPLE_SLUGS].sort());
  });
});
