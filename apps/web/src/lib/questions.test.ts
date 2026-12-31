import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import nextConfig from "../../next.config";
import { afterSignIn, EXAMPLE_QUESTION_SLUG, passageToSave, questionPath, questionSlugOf, signupToSaveHref, withoutPassageToSave } from "./questions";

const DEFINITION = fileURLToPath(new URL("../../../../services/api/app/curated_examples.json", import.meta.url));
const PASSAGE = "e6ecda70-a4c6-536b-8c72-c0da877b6cb0";

describe("question pages", () => {
  it("opens a page the API has for Try an Example, and sends the old address there", async () => {
    const definition = JSON.parse(readFileSync(DEFINITION, "utf8")) as { examples: { slug: string }[] };
    expect(definition.examples.map((e) => e.slug)).toContain(EXAMPLE_QUESTION_SLUG);
    expect(await nextConfig.redirects!()).toContainEqual({
      source: "/guest/example", destination: questionPath(EXAMPLE_QUESTION_SLUG), permanent: false });
  });

  it("reads a slug only from a question page's own path", () => {
    expect(questionSlugOf("/questions/why-pray")).toBe("why-pray");
    for (const path of ["/questions", "/questions/", "/questions/a/b", "/questions/A%20b", "/search"]) {
      expect(questionSlugOf(path), path).toBeNull();
    }
  });

  it("carries the passage to save through sign-up and takes it out again", () => {
    const next = new URL(signupToSaveHref("why-pray", PASSAGE), "http://x").searchParams.get("next");
    expect(afterSignIn(next)).toBe(`/questions/why-pray?save=${PASSAGE}`);
    expect(passageToSave(`?save=${PASSAGE}`)).toBe(PASSAGE);
    expect(passageToSave("?save=<script>")).toBeNull();
    expect(withoutPassageToSave(`?a=1&save=${PASSAGE}`)).toBe("?a=1");
    expect(withoutPassageToSave(`?save=${PASSAGE}`)).toBe("");
  });

  it("leads nowhere but a question page or search after signing in", () => {
    for (const next of [null, "", "/", "//evil.example", "/\\evil.example", "https://evil.example/questions/x",
      "/questions/../settings", "/questions//evil.example", "/settings", "/questions/x#y"]) {
      expect(afterSignIn(next), String(next)).toBe("/search");
    }
    expect(afterSignIn("/questions/why-pray?save=nonsense&x=1")).toBe("/questions/why-pray");
  });
});
