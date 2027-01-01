// @vitest-environment jsdom

import { afterEach, describe, expect, it } from "vitest";
import { addressToAskFor, checkMove, isForSomeoneElse } from "./audience";

const signIn = () => { document.cookie = "sb-test-auth-token.0=x; path=/"; };
afterEach(() => { document.cookie = "sb-test-auth-token.0=; path=/; max-age=0"; });

describe("a page fetched ahead, opened after signing in or out", () => {
  it.each(["/", "/login", "/signup", "/search/guest", "/guest/sources", "/guest/about", "/guest/feedback", "/reader/guest/x"])("%s is for a guest", (path) => {
    expect(isForSomeoneElse(path, true)).toBe(true);
    expect(isForSomeoneElse(path, false)).toBe(false);
  });

  it.each(["/search", "/sources", "/history", "/bookmarks", "/about", "/feedback", "/reader/x"])("%s is for an account", (path) => {
    expect(isForSomeoneElse(path, false)).toBe(true);
    expect(isForSomeoneElse(path, true)).toBe(false);
  });

  it.each(["/privacy", "/questions/why-pray", "/library/x/y", "/update-password"])("%s is for everyone", (path) => {
    expect(isForSomeoneElse(path, true)).toBe(false);
    expect(isForSomeoneElse(path, false)).toBe(false);
  });

  it("is asked for again, but Back shows what the tab showed", () => {
    checkMove("/guest/sources", "push");
    expect(addressToAskFor()).toBeNull();
    signIn();
    checkMove("/guest/sources?a=1", "push");
    expect(addressToAskFor()).toBe("/guest/sources");
    checkMove("/search/guest", "traverse");
    expect(addressToAskFor()).toBeNull();
  });
});
