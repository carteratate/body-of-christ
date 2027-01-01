export const THEME_COOKIE = "theocorpus-theme";

/** Sets the visitor's theme before the page is first painted, so nothing flashes. The server
 *  cannot: one copy of a page serves both themes. */
export const THEME_SCRIPT = `if(/(?:^|; )${THEME_COOKIE}=light(?:;|$)/.test(document.cookie))document.documentElement.setAttribute("data-theme","light")`;

/** Puts the theme back if React had to draw the whole page again, which drops it. */
export function keepTheme(): void {
  if (!document.documentElement.hasAttribute("data-theme") && new RegExp(`(?:^|; )${THEME_COOKIE}=light(?:;|$)`).test(document.cookie)) {
    document.documentElement.setAttribute("data-theme", "light");
  }
}

/** The theme this browser's next page load starts in. */
export function writeThemeCookie(theme: string): void {
  document.cookie = `${THEME_COOKIE}=${theme}; path=/; max-age=31536000; SameSite=Lax`;
}
