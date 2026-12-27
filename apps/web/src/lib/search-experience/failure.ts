export function classifySearchErrorCode(message: string): string {
  const lower = message.toLowerCase();
  if (lower.includes("rate limit") || lower.includes("429")) return "rate_limit";
  if (lower.includes("unauthorized") || lower.includes("401") || lower.includes("403")) {
    return "auth_error";
  }
  // "Load failed" is Safari's message for a request that never got through.
  if (lower.includes("network") || lower.includes("fetch") || lower === "load failed") return "network_error";
  return "server_error";
}
