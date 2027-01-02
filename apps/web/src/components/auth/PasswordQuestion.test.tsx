// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { PasswordQuestion } from "./PasswordQuestion";

vi.mock("@/lib/supabase/client", () => ({ createClient: () => ({ auth: { getSession: async () => ({ data: { session: { access_token: "renewed" } } }) } }) }));

const onAnswered = vi.fn(async () => {}), onSignOut = vi.fn();
function show(...answers: number[]) {
  const asked = vi.fn();
  answers.forEach((status) => asked.mockResolvedValueOnce(new Response(null, { status })));
  vi.stubGlobal("fetch", asked);
  render(<PasswordQuestion email="anna@example.test" onAnswered={onAnswered} onSignOut={onSignOut} />);
  return () => asked.mock.calls.map(([, init]) => JSON.parse(init.body));
}
const keep = (password: string) => {
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: password } });
  fireEvent.click(screen.getByRole("button", { name: "Keep it" }));
};
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.clearAllMocks(); });

it("keeps the password once it is right", async () => {
  const sent = show(403, 204);
  keep("guess");
  expect((await screen.findByRole("alert")).textContent).toContain("isn't this account's password");
  expect(onAnswered).not.toHaveBeenCalled();
  keep("first-one");
  await waitFor(() => expect(onAnswered).toHaveBeenCalledOnce());
  expect(sent()).toEqual([{ action: "keep", password: "guess" }, { action: "keep", password: "first-one" }]);
});

it("removes it, and offers another try when that did not go through", async () => {
  const sent = show(503, 204);
  fireEvent.click(screen.getByRole("button", { name: "Remove the password" }));
  expect((await screen.findByRole("alert")).textContent).toContain("couldn't save your answer");
  fireEvent.click(screen.getByRole("button", { name: "Remove the password" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalledOnce());
  expect(sent()).toEqual([{ action: "remove" }, { action: "remove" }]);
  expect(vi.mocked(fetch).mock.calls[0][1]?.headers).toMatchObject({ Authorization: "Bearer renewed" });
});

it("moves on when another device has ended this session", async () => {
  show(401);
  fireEvent.click(screen.getByRole("button", { name: "Remove the password" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalledOnce());
});
