/**
 * The passage's role in its document, when naming it prevents a misreading.
 *
 * A Summa "Objection N" is a position Aquinas states IN ORDER TO REFUTE. Ingest strips
 * that marker out of `content` and into `unit_label`, so the passage itself reads as a
 * flat assertion — "It would seem that fear causes involuntariness simply..." — with
 * nothing in the text, the citation, or the collection tag to say whose position it is.
 * Rendered or copied unmarked, it presents the opposite of his teaching as his teaching.
 *
 * The attached-passage feature adds Aquinas's answer to the opened card. This names the
 * passage's own role wherever its text travels: the caption above the opened text, the
 * clipboard, the accessible name. The collapsed header shows no text, so it carries no
 * role (Carter, 12 Nov 2026).
 *
 * Returns null when there is no role, and for collections whose `unit_label` is a
 * locator rather than an argumentative role ("Can. 1055 §1", "§17") — naming those adds
 * noise without preventing anything. That exclusion is what the allow-list does.
 *
 * It also returns null when the citation already contains the role, which is currently
 * INERT: 0 of 26,748 labelled Summa chunks have their `unit_label` inside their
 * `reference`, and the allow-list already removes the collections whose references do
 * carry their locator. Kept as a cheap guard against a reference format that starts
 * naming the role, rather than as a rule that fires today.
 */
const ROLE_BEARING_COLLECTIONS = new Set(["summa"]);

export function displayRole(
  collection: string,
  unitLabel: string | null | undefined,
  reference: string | null,
): string | null {
  if (!unitLabel || !ROLE_BEARING_COLLECTIONS.has(collection)) return null;
  const role = unitLabel.trim();
  if (!role) return null;
  // Already in the citation the user is reading; repeating it is noise.
  if (reference && reference.includes(role)) return null;
  return role;
}

/**
 * True when the passage's own first words are its role, as in 3,122 of 3,260 Summa
 * answers ("I answer that, ...") and 3,044 of 3,050 "On the contrary, ..." passages
 * (live corpus, 20 Nov 2026), and 44 Catechism paragraphs with their own number. The
 * opened card leaves its caption off, and the reader its inline label, either of which
 * would read as the same words twice. A continued answer or a second sed contra does not open
 * with them and keeps its caption, as an objection always does ("It would seem...").
 * The role stays in the header's accessible name and the copied citation either way.
 */
export function opensWithRole(content: string, role: string): boolean {
  const text = content.trimStart().toLowerCase();
  const words = role.trim().toLowerCase();
  if (!words || !text.startsWith(words)) return false;
  return !/[a-z0-9]/.test(text.charAt(words.length));
}

/**
 * The label shown above a passage that states a position its document rejects
 * (`voice: "rejected"`, corpus cleanup 2.4d): its `unit_label` ("Condemned proposition
 * 10", "Objection 2"), or null for any other passage. Restored searches and bookmarks
 * skip the stream decoder, so the voice is checked here rather than trusted.
 */
export function rejectedLabel(source: {
  voice?: string | null;
  unit_label?: string | null;
}): string | null {
  if (source.voice !== "rejected") return null;
  return source.unit_label?.trim() || "Rejected position";
}

/** A passage set off in another voice: which voice, and the label above it. */
export type VoiceCaption = { voice: "rejected" | "condemned"; label: string };

/**
 * The caption for a passage in either voice, or null for one in neither: a rejected
 * position (above), or a document by a writer the Church condemned that a history
 * records (`voice: "condemned"`, 5.6a), labelled with its `unit_label` ("Letter of Arius
 * to Eusebius of Nicomedia").
 */
export function voiceCaption(source: {
  voice?: string | null;
  unit_label?: string | null;
}): VoiceCaption | null {
  const rejected = rejectedLabel(source);
  if (rejected) return { voice: "rejected", label: rejected };
  if (source.voice !== "condemned") return null;
  return { voice: "condemned", label: source.unit_label?.trim() || "Document by a condemned writer" };
}

/**
 * What the caption says after its label: "a position the document rejects", or "by a writer
 * the Church condemned; recorded by Socrates Scholasticus" (`recordedBy`, the document's
 * author; without one it stops after "condemned"). One wording for the caption and the
 * copied citation.
 */
export function voiceSays(caption: VoiceCaption, recordedBy?: string | null): string {
  if (caption.voice === "rejected") return "a position the document rejects";
  const historian = recordedBy?.trim();
  return `by a writer the Church condemned${historian ? `; recorded by ${historian}` : ""}`;
}

/**
 * The bracket a copied citation carries for a passage in another voice: a rejected
 * position's label alone, which says what it is ("Condemned proposition 10"), or a
 * condemned writer's document with the caption's words, since its label is only the
 * document's name (Carter, 10 Dec 2026).
 */
export function voiceCopyLabel(caption: VoiceCaption | null, recordedBy?: string | null): string | null {
  if (!caption) return null;
  if (caption.voice === "rejected") return caption.label;
  return `${caption.label} · ${voiceSays(caption, recordedBy)}`;
}
