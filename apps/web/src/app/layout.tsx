import type { Metadata } from "next";
import { Geist, Geist_Mono, Judson } from "next/font/google";
import "./globals.css";
import { PostHogProvider } from "@/components/layout/PostHogProvider";
import { AuthenticatedRouteShell } from "@/components/layout/AuthenticatedRouteShell";
import { SITE_TAGLINE } from "@/lib/site-description";
import { EARLY_ANSWERS_SCRIPT } from "@/lib/early-answers";
import { THEME_SCRIPT } from "@/lib/theme-cookie";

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
  // Only Feedback's reference number is set in it.
  preload: false,
});

export const metadata: Metadata = {
  title: "TheoCorpus",
  description: SITE_TAGLINE,
};

// It reads nothing of the request, so a page that is the same for everyone is made once, at
// build, and served from the cache nearest the reader. A cookie read here would end that for
// every page: what depends on the visitor belongs in the browser or the middleware.
export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${judson.variable} ${geistSans.variable} ${geistMono.variable} h-full`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        <script dangerouslySetInnerHTML={{ __html: EARLY_ANSWERS_SCRIPT }} />
      </head>
      <body className="h-full antialiased">
        <PostHogProvider>
          <AuthenticatedRouteShell>{children}</AuthenticatedRouteShell>
        </PostHogProvider>
      </body>
    </html>
  );
}
