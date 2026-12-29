import Document, { Head, Html, Main, NextScript, type DocumentContext, type DocumentInitialProps } from "next/document";
import { ChapterLinks, getChapterLinks, type ChapterLink } from "@/components/public-library/ChapterLinks";
import { THEME_COOKIE } from "@/lib/theme-cookie";

// One cached page serves both themes, so the server cannot read the visitor's choice (the
// app's layout does). This runs before the page is first painted, so nothing flashes.
const THEME = `if(/(?:^|; )${THEME_COOKIE}=light(?:;|$)/.test(document.cookie))document.documentElement.setAttribute("data-theme","light")`;

export default class PublicPagesDocument extends Document<{ links: ChapterLink[] }> {
  static async getInitialProps(ctx: DocumentContext): Promise<DocumentInitialProps & { links: ChapterLink[] }> {
    return { ...await Document.getInitialProps(ctx), links: getChapterLinks(ctx.res) };
  }

  render() {
    // Next repeats the address asked for in the page's data. A 404 says nothing about it.
    const data = this.props.__NEXT_DATA__;
    if (data.props.pageProps && "problem" in data.props.pageProps) data.query = {};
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
          <ChapterLinks links={this.props.links} />
          <NextScript />
        </body>
      </Html>
    );
  }
}
