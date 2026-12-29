import { Head, Html, Main, NextScript } from "next/document";
import { THEME_COOKIE } from "@/lib/theme-cookie";

// One cached page serves both themes, so the server cannot read the visitor's choice (the
// app's layout does). This runs before the page is first painted, so nothing flashes.
const THEME = `if(/(?:^|; )${THEME_COOKIE}=light(?:;|$)/.test(document.cookie))document.documentElement.setAttribute("data-theme","light")`;

export default function PublicPagesDocument() {
  return (
    <Html lang="en">
      <Head>
        <script dangerouslySetInnerHTML={{ __html: THEME }} />
        <link rel="icon" href="/favicon.ico" />
        <link rel="apple-touch-icon" href="/icons/theocorpus-192.png" />
        <link rel="manifest" href="/manifest.webmanifest" />
      </Head>
      <body className="antialiased">
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}
