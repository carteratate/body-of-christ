// @vitest-environment jsdom

import { act } from "react";
import { hydrateRoot } from "react-dom/client";
import { renderToString } from "react-dom/server";
import { afterEach, describe, expect, it } from "vitest";

import { hasReaderReturnMarker } from "./readerNavigation";
import { useReaderReturnKey } from "./useReaderReturnKey";

function Link() {
  const { returnKey, markReturn } = useReaderReturnKey("question");
  return <a href={`/reader?returnKey=${returnKey ?? ""}`} onClick={(e) => { e.preventDefault(); markReturn(); }}>Open</a>;
}

afterEach(() => { document.body.innerHTML = ""; sessionStorage.clear(); });

describe("useReaderReturnKey", () => {
  it("marks the key a server-rendered link's href carries after hydration", async () => {
    const container = document.createElement("div");
    container.innerHTML = renderToString(<Link />);
    document.body.appendChild(container);
    await act(async () => { hydrateRoot(container, <Link />); });
    const link = container.querySelector("a")!;
    const key = new URL(link.href, "http://x").searchParams.get("returnKey");
    expect(key).toMatch(/^[0-9a-f-]{36}$/);
    await act(async () => { link.click(); });
    expect(hasReaderReturnMarker(key, "question")).toBe(true);
  });
});
