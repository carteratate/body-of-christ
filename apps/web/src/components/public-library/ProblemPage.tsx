import Head from "next/head";
import NotFound from "@/app/not-found";
import { PageErrorState } from "@/components/common/PageStates";
import type { Problem } from "@/lib/public-library/serve";

/** A 404 or 503, as the rest of the site shows them. It never says which document was
 *  asked for, or that there is one. */
export function ProblemPage({ problem }: Problem) {
  return (
    <>
      <Head>
        <title>{problem === "missing" ? "Page not found | TheoCorpus" : "Temporarily unavailable | TheoCorpus"}</title>
        <meta name="robots" content="noindex" />
      </Head>
      {problem === "missing" ? <NotFound /> : <PageErrorState reset={() => window.location.reload()} />}
    </>
  );
}
