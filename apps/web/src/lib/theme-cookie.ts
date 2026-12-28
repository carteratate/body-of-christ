export const THEME_COOKIE = "theocorpus-theme";

/** The theme the server renders the next page load in (read by app/layout.tsx). */
export function writeThemeCookie(theme: string): void {
  document.cookie = `${THEME_COOKIE}=${theme}; path=/; max-age=31536000; SameSite=Lax`;
}
