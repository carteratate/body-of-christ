/** Small checks for reading untyped JSON: API bodies and browser storage. */

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** The string as sent, or null for anything else. */
export function optionalText(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

/** The string trimmed, or null when it is blank or not a string. */
export function trimmedText(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}
