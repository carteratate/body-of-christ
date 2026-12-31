import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { confirmedSignupMethod, SIGNUP_COOKIE } from "@/lib/analytics-rules";
import { questionSlugOf } from "@/lib/questions";

export async function GET(request: NextRequest) {
  const { searchParams, origin } = new URL(request.url);
  const code = searchParams.get("code");
  // Only same-origin paths: "//host" or "@host" would leave the site.
  const requestedNext = searchParams.get("next");
  const next = requestedNext?.startsWith("/") && !requestedNext.startsWith("//") ? requestedNext : "/search";

  if (code) {
    const supabaseResponse = NextResponse.redirect(`${origin}${next}`);

    const supabase = createServerClient(
      process.env.NEXT_PUBLIC_SUPABASE_URL!,
      process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
      {
        cookies: {
          getAll() {
            return request.cookies.getAll();
          },
          setAll(cookiesToSet) {
            cookiesToSet.forEach(({ name, value, options }) =>
              supabaseResponse.cookies.set(name, value, options),
            );
          },
        },
      },
    );

    const { data, error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) {
      // A just-confirmed new account: the browser counts it once (lib/analytics.ts).
      // Only the method goes in the cookie, never the account. Best effort: nothing
      // here may keep the session from being returned.
      try {
        const signup = confirmedSignupMethod(data?.user, searchParams.get("flow"));
        if (signup) {
          supabaseResponse.cookies.set(SIGNUP_COOKIE, signup, { path: "/", maxAge: 600, sameSite: "lax", httpOnly: false });
        }
      } catch {
        // Analytics only.
      }
      return supabaseResponse;
    }
  }

  // Email links land here too, so only a flow LoginForm marked as Google gets
  // the Google message; an expired confirmation link keeps its own.
  const reason = searchParams.get("flow") === "google" ? "oauth" : "auth";
  const failed = new URL("/login", origin);
  failed.searchParams.set("error", reason);
  // A confirmation link opened in another browser fails here, its account made: signing in
  // still leads back to the question page and the passage to save.
  if (questionSlugOf(next.split("?", 1)[0])) failed.searchParams.set("next", next);
  return NextResponse.redirect(failed);
}
