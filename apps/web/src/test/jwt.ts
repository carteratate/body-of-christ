/** An unsigned token carrying `subject`; `suffix` tells two tokens of one user apart. */
export function jwtForSubject(subject: string, suffix: string): string {
  const payload = btoa(JSON.stringify({ sub: subject })).replace(/=/g, "").replace(/\+/g, "-").replace(/\//g, "_");
  return `header.${payload}.${suffix}`;
}
