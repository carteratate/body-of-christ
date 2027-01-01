import Document, { Head, Html, Main, NextScript, type DocumentContext, type DocumentInitialProps } from "next/document";
import { ChapterLinks, getChapterLinks, type ChapterLink } from "@/components/public-library/ChapterLinks";
import { THEME_SCRIPT } from "@/lib/theme-cookie";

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
          <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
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
