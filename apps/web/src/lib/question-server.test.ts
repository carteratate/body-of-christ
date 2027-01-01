import { afterEach, describe, expect, it, vi } from "vitest";
import { soon } from "./question-server";

afterEach(() => { vi.useRealTimers(); });

describe("how long a question page is waited for", () => {
  const slow = () => new Promise<string>((resolve) => setTimeout(() => resolve("page"), 3000));

  it("gives a reader the answer if it is quick, and otherwise lets the loading screen show", async () => {
    vi.useFakeTimers();
    expect(await soon(Promise.resolve("page"), "Mozilla/5.0 Safari")).toBe("page");
    const answer = soon(slow(), "Mozilla/5.0 (iPhone) Safari");
    await vi.advanceTimersByTimeAsync(300);
    expect(await answer).toBeUndefined();
  });

  it.each(["Mozilla/5.0 (compatible; Googlebot/2.1)", "facebookexternalhit/1.1", "WhatsApp/2.2", "Slackbot-LinkExpanding 1.0", "Mozilla/5.0 (compatible; Google-InspectionTool/1.0;)", "Mozilla/5.0 (compatible; Bluesky Cardyb/1.1)", "Perplexity-User/1.0", null])("gives %s the whole page", async (agent) => {
    vi.useFakeTimers();
    const answer = soon(slow(), agent);
    await vi.advanceTimersByTimeAsync(3100);
    expect(await answer).toBe("page");
  });
});
