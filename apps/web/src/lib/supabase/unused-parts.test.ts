// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

// As next.config.ts has it in the browser. A new supabase-js that asks more of these parts
// fails here, and not at sign-in.
for (const name of ["postgrest-js", "storage-js", "functions-js", "realtime-js"]) {
  vi.doMock(`@supabase/${name}`, () => import("./unused-parts"));
}

const user = { id: "u", email: "a@example.test", aud: "authenticated", app_metadata: {}, user_metadata: {}, created_at: "" };

describe("Supabase's client without the parts this site never uses", () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it("still signs in, tells the page, renews and signs out", async () => {
    let token = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => String(url).includes("/token")
      ? Response.json({ access_token: `e30.${btoa(JSON.stringify({ exp: 4e9, n: ++token }))}.x`, refresh_token: "r", token_type: "bearer", expires_in: 3600, user })
      : Response.json(user)));
    const parts = await import("./unused-parts");
    const told = vi.spyOn(parts.RealtimeClient.prototype, "setAuth");
    const { createClient } = await import("@supabase/supabase-js");
    const events: string[] = [];
    const supabase = createClient("http://auth.test", "key");
    supabase.auth.onAuthStateChange((event) => { events.push(event); });

    const { data, error } = await supabase.auth.signInWithPassword({ email: user.email, password: "p" });
    expect(error).toBeNull();
    expect((await supabase.auth.getSession()).data.session?.access_token).toBe(data.session?.access_token);
    expect((await supabase.auth.refreshSession()).error).toBeNull();
    await supabase.auth.signOut({ scope: "local" });
    expect((await supabase.auth.getSession()).data.session).toBeNull();
    await vi.waitFor(() => expect(events).toEqual(expect.arrayContaining(["SIGNED_IN", "TOKEN_REFRESHED", "SIGNED_OUT"])));
    // The stand-ins were the ones in use.
    expect(told).toHaveBeenCalled();
  });
});
