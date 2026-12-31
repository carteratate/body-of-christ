import type { Metadata } from "next";
import { Geist, Geist_Mono, Judson } from "next/font/google";
import { cookies } from "next/headers";
import "./globals.css";
import { PostHogProvider } from "@/components/layout/PostHogProvider";
import { AuthenticatedRouteShell } from "@/components/layout/AuthenticatedRouteShell";
import { SITE_TAGLINE } from "@/lib/site-description";
import { isSessionCookie } from "@/lib/session-cookie";
import { THEME_COOKIE } from "@/lib/theme-cookie";

// Brand heading font, set in capitals by .font-brand in globals.css.
const judson = Judson({
  variable: "--font-judson",
  subsets: ["latin"],
  weight: ["400"],
});

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "TheoCorpus",
  description: SITE_TAGLINE,
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const cookieStore = await cookies();
  const theme = cookieStore.get(THEME_COOKIE)?.value;
  // A session the middleware has just ended is still listed, emptied.
  const hasSession = cookieStore.getAll().some((cookie) => cookie.value !== "" && isSessionCookie(cookie.name));

  return (
    <html
      lang="en"
      suppressHydrationWarning
      data-theme={theme === "light" ? "light" : undefined}
      className={`${judson.variable} ${geistSans.variable} ${geistMono.variable} h-full`}
    >
      <body className="h-full antialiased">
        <PostHogProvider>
          <AuthenticatedRouteShell hasSession={hasSession}>{children}</AuthenticatedRouteShell>
        </PostHogProvider>
      </body>
    </html>
  );
}
