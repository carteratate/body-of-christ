// @vitest-environment jsdom

import { renderToString } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { frameOf } from "./frames";
import { MissingPage } from "./MissingPage";

vi.mock("next/navigation", () => ({ usePathname: () => "/_not-found", useRouter: () => ({ push: () => {}, prefetch: () => {} }) }));

const html = renderToString(<MissingPage><p>The page itself</p></MissingPage>);
const drawn = document.createElement("template");
drawn.innerHTML = html;
const script = drawn.content.querySelector("script")!.textContent!;

afterEach(() => {
  document.documentElement.removeAttribute("data-missing");
  document.cookie = "sb-test-auth-token.0=; path=/; max-age=0";
});

describe("Page not found before the page comes to life", () => {
  it.each(["/nope", "/sources/nope", "/search/guest/nope", "/guest/nope", "/reader/a/b", "/reader/guest/a/b", "/questions/nope",
    "/questions/a/b", "/questions/Nope", "/sourcesnope", "/library/x", "/"])("%s shows the copy in its own frame", (path) => {
    for (const signedIn of [false, true]) {
      document.cookie = signedIn ? "sb-test-auth-token.0=x; path=/" : "sb-test-auth-token-code-verifier=x; path=/";
      document.documentElement.removeAttribute("data-missing");
      window.history.replaceState(null, "", path);
      new Function(script)();
      expect((document.documentElement.getAttribute("data-missing") ?? "").split(" ")[0]).toBe(frameOf(path, signedIn) ?? "");
    }
  });

  it("has the message once in each frame and once alone", () => {
    expect(html.match(/Page not found/g)).toHaveLength(3);
  });
});
