import { expect, it } from "vitest";

import { classifySearchErrorCode } from "./failure";

it.each([
  ["Rate limit exceeded", "rate_limit"],
  ["API error 429", "rate_limit"],
  ["API error 401", "auth_error"],
  ["API error 403", "auth_error"],
  ["Failed to fetch", "network_error"],
  ["NetworkError when attempting to fetch resource.", "network_error"],
  ["Load failed", "network_error"],
  ["API error 500", "server_error"],
])("classifies %j as %s", (message, code) => {
  expect(classifySearchErrorCode(message)).toBe(code);
});
