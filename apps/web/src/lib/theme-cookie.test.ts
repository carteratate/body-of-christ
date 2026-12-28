// @vitest-environment jsdom

import { expect, it } from "vitest";
import { THEME_COOKIE, writeThemeCookie } from "./theme-cookie";

it("replaces the stored theme", () => {
  writeThemeCookie("light");
  expect(document.cookie).toContain(`${THEME_COOKIE}=light`);
  writeThemeCookie("dark");
  expect(document.cookie).toContain(`${THEME_COOKIE}=dark`);
  expect(document.cookie).not.toContain("light");
});
