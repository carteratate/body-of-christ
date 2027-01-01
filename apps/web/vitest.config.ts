import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  // So that unused-parts.test.ts can swap parts of it.
  test: { server: { deps: { inline: [/@supabase\//] } } },
});
