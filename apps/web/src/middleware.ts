import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { authStateFromClaims, redirectWithSession, withSession, type AuthState } from "@/lib/supabase/middleware";
import { carriedLinkMarkers } from "@/lib/analytics-rules";
import { API_IS_SLOW, questionSlugs, soon } from "@/lib/question-server";
import { afterSignIn, questionPath, QUESTIONS_PATH, questionSlugOf, SIGNED_IN_SEGMENT } from "@/lib/questions";
import { isSessionCookie } from "@/lib/session-cookie";

export default async function middleware(request: NextRequest) {
  let supabaseResponse = NextResponse.next({ request });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet, headers) {
          cookiesToSet.forEach(({ name, value }) =>
            request.cookies.set(name, value),
          );
          supabaseResponse = NextResponse.next({ request });
          cookiesToSet.forEach(({ name, value, options }) =>
            supabaseResponse.cookies.set(name, value, options),
          );
          Object.entries(headers ?? {}).forEach(([key, value]) =>
            supabaseResponse.headers.set(key, value),
          );
        },
      },
    },
  );

  // Refresh the session, then verify the access token locally against the
  // project's cached JWKS: no Auth server call unless the token needs refreshing.
  // Do not add any logic between createServerClient and getClaims, and never
  // return before it: a refresh writes the rotated cookies during this call.
  let auth: AuthState;
  try {
    auth = authStateFromClaims(await supabase.auth.getClaims());
  } catch {
    auth = "unknown";
  }

  const { pathname } = request.nextUrl;
  // An analytics link's markers (`?internal=`, a valid `?ref=`) survive the redirect,
  // validated, so a signed-in visit to "/?internal=1" still marks the browser.
  const markers = carriedLinkMarkers(request.nextUrl.search);
  const redirect = (path: string) => {
    const target = new URL(path, request.url);
    for (const [key, value] of markers) target.searchParams.set(key, value);
    return redirectWithSession(target, supabaseResponse);
  };

  // Returning users go straight to the app.
  if (pathname === "/") {
    return auth === "signed-in" ? redirect("/search") : supabaseResponse;
  }

  const isDevelopmentPreview = process.env.NODE_ENV === "development" && request.nextUrl.searchParams.get("preview") === "1";

  // ── Guest search page rules ──────────────────────────────────────────────
  if (pathname.startsWith("/search/guest")) {
    if (isDevelopmentPreview) return supabaseResponse;
    if (auth === "signed-in") {
      // Logged-in users get the full experience
      return redirect("/search");
    }
    return supabaseResponse;
  }

  if (pathname.startsWith("/reader/guest/")) {
    if (isDevelopmentPreview) return supabaseResponse;
    if (auth === "signed-in") return redirect(pathname.replace("/reader/guest/", "/reader/") + request.nextUrl.search);
    return supabaseResponse;
  }

  // A question page is for everyone. One that does not exist is a 404, decided here: the
  // app's loading screen sends a 200 before a page can say so. If the API cannot list them,
  // the page itself tries.
  if (pathname.startsWith(`${QUESTIONS_PATH}/`)) {
    const slugs = await soon(questionSlugs(), request.headers.get("user-agent"));
    // The page need not wait for it a second time before showing its loading screen.
    if (slugs === undefined) request.headers.set(API_IS_SLOW, "1");
    const slug = questionSlugOf(pathname);
    const rewrite = (path: string) => {
      const target = request.nextUrl.clone();
      target.pathname = path;
      return withSession(NextResponse.rewrite(target, { request }), supabaseResponse);
    };
    if (slugs && !(slug && slugs.includes(slug))) return rewrite("/questions/missing/page");
    // A session the refresh above has just ended is still listed, emptied.
    const hasSession = request.cookies.getAll().some((cookie) => cookie.value !== "" && isSessionCookie(cookie.name));
    return slug && hasSession ? rewrite(`${questionPath(slug)}/${SIGNED_IN_SEGMENT}`)
      : slugs === undefined ? withSession(NextResponse.next({ request }), supabaseResponse) : supabaseResponse;
  }

  if (pathname === "/guest/about" || pathname === "/guest/about/sources" || pathname === "/guest/feedback" || pathname === "/guest/sources") {
    if (auth === "signed-in") return redirect(pathname.replace("/guest", ""));
    return supabaseResponse;
  }

  if (auth === "signed-out" && (pathname === "/about" || pathname === "/about/sources" || pathname === "/feedback" || pathname === "/sources")) {
    return redirect(`/guest${pathname}`);
  }

  // ── Authenticated-only routes ────────────────────────────────────────────
  if (
    auth === "signed-out" &&
    (pathname.startsWith("/chat") ||
      pathname.startsWith("/search") ||
      pathname.startsWith("/history") ||
      pathname.startsWith("/bookmarks") ||
      pathname.startsWith("/reader"))
  ) {
    return redirect("/login");
  }

  if (auth === "signed-in" && (pathname === "/login" || pathname === "/signup")) {
    return redirect(afterSignIn(request.nextUrl.searchParams.get("next")));
  }

  return supabaseResponse;
}

export const config = {
  matcher: [
    "/",
    "/chat/:path*",
    "/search/:path*",
    "/history/:path*",
    "/feedback/:path*",
    "/about/:path*",
    "/guest/:path*",
    "/questions/:path*",
    "/sources",
    "/bookmarks/:path*",
    "/reader/:path*",
    "/login",
    "/signup",
  ],
};
