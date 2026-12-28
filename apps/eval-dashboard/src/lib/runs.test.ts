import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RunListing } from "./types";

// The Runs page must render a damaged run as a row, not crash on it.
describe("runs listing", () => {
  it("renders a damaged run beside a readable one", async () => {
    const runs: RunListing[] = [
      { run_id: "broken", created_at: "", error: "cannot be read (JSONDecodeError)" },
      {
        run_id: "ok",
        created_at: "2026-12-20T00:00:00Z",
        mode: "offline",
        suite: "fixture-prayer",
        git_sha: "x",
        corpus_publication: "c",
        metric_version: null,
        judge_version: null,
        collection_order: [],
        exported_at: null,
        arms: ["a111"],
        indicators: {
          fixture: true,
          replay: false,
          synthetic_judgments: true,
          sources: ["fixture"],
          judge_backends: ["synthetic"],
          billing: ["fake"],
          mode: "offline",
          notes: [],
  final_selection: false,
  model_comparison: false,
  threshold_study: false,
        },
      },
    ];
    const { RunsTable } = await import("../components/RunsTable");
    const html = renderToStaticMarkup(RunsTable({ runs }));
    expect(html).toContain("cannot be read (JSONDecodeError)");
    expect(html).toContain("practice data · made-up grades · no real calls");
  });
});
