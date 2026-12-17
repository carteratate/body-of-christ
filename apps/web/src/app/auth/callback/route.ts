import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { confirmedSignupMethod, SIGNUP_COOKIE, SIGNUP_SEEN_COOKIE } from "@/lib/analytics-rules";

async function accountHash(id: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`theocorpus-signup:${id}`));
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("").slice(0, 32);
}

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
        if (signup && data?.user?.id) {
          // Once per account in this browser: a second sign-in inside the first-sign-in
          // window (signing out and straight back in) is not a second signup.
          const seen = await accountHash(data.user.id);
          if (request.cookies.get(SIGNUP_SEEN_COOKIE)?.value !== seen) {
            supabaseResponse.cookies.set(SIGNUP_COOKIE, signup, { path: "/", maxAge: 600, sameSite: "lax", httpOnly: false });
            supabaseResponse.cookies.set(SIGNUP_SEEN_COOKIE, seen, { path: "/auth", maxAge: 60 * 60 * 24 * 365, sameSite: "lax", httpOnly: true, secure: origin.startsWith("https:") });
          }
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
  return NextResponse.redirect(`${origin}/login?error=${reason}`);
}
