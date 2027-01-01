import type { TocEntry } from "@/lib/api";
import { whenIdle } from "@/lib/whenIdle";

/**
 * What a chapter is about, read out of its label, for page titles and descriptions.
 *
 * A label is a place, a subject or both: "Book X, Chapter I. How our sixth combat is…",
 * "Book II", "Question 1 - Sacred Doctrine — Article 2 - Whether it is a science?". A title
 * starts with the subject and drops the numbers before it, unless there is no subject or
 * another chapter of the book would get the same title. Only the label's own words are used.
 */

const UNIT = "(?:Book|Chapter|Chap\\.|Capitulum|Cap\\.|Part|Section|§|Homily|Letter|Epistle|Question|Article|Sermon|Canon|Tractate|Lecture|Session|Conference|Discourse|Oration|Dialogue|Treatise|Meditation|Consideration|Fragment|Testimony|Hymn|Stanza|Paragraph|Visit|Note|Volume|Instruction|Exercise|Retreat|Step|Rule|Maxim|Proposition)s?";
const ORDINAL = "(?:First|Second|Third|Fourth|Fifth|Sixth|Seventh|Eighth|Ninth|Tenth)";
const COUNT = "(?:[IVXLCDM]+|\\d+)";
const NUMBER = `${COUNT}(?:\\s*[–-]\\s*${COUNT})?\\b`;
/** "Chapter XX", "First Part", "Book Second" or, before a full stop or colon, "XX". */
const PLACE = new RegExp(
  `^(?:${UNIT}\\s*(?:${NUMBER}|${ORDINAL}\\b)|${ORDINAL} ${UNIT}\\b|${NUMBER}(?=[.:]))(?:\\s*\\([^)]{1,40}\\))?`);
const SEPARATOR = /^(?:\.?—|\s+—|\s*[·:;,.](?=\s|$)|\s+[-–](?=\s)|$)\s*/;
const BOUNDARY = /(?:\s·\s|,\s|\s—\s|:\s|\.\s)/g;

interface Place { start: number; end: number; subject: number }

function places(label: string): Place[] {
  const found: Place[] = [];
  const at = (start: number) => {
    const place = PLACE.exec(label.slice(start));
    const separator = place && SEPARATOR.exec(label.slice(start + place[0].length));
    if (!place || !separator) return;
    const end = start + place[0].length;
    const number = /^\(\d+\.\)\s*/.exec(label.slice(end + separator[0].length));
    found.push({ start, end, subject: end + separator[0].length + (number?.[0].length ?? 0) });
  };
  at(0);
  for (const boundary of label.matchAll(BOUNDARY)) {
    const start = boundary.index + boundary[0].length;
    // "IX. 1–5": what follows a place's own number is not a second place.
    // Nor is a bare number inside a sentence ("John xvii. 3. and the Like").
    if (start > (found.at(-1)?.end ?? -1) && !(/^[.:]/.test(boundary[0]) && /^[IVXLCDM\d]+\b/.test(label.slice(start)))) at(start);
  }
  return found;
}

/** Whether the words say something without the number before them. */
function isSubject(words: string): boolean {
  if (/^\d+\s*[–-]\s*\d+\b/.test(words)) return false;   // verses: "31–42, and XX. 1-9"
  if (/^\p{Ll}/u.test(words)) return false;   // the end of a phrase, not the start of one
  if (/^(?:another|the same)\b(?: (?:subject|argument))?[^a-z]*(?:is )?(?:continued)?[^a-z]*$/i.test(words)) return false;
  return words.split(/[^\p{L}]+/u).some((word) => word.length >= 3 && !/^[ivxlcdm]+$/i.test(word));
}

export function cut(text: string, limit: number): string {
  if (text.length <= limit) return text;
  const short = text.slice(0, limit + 1);
  return `${short.slice(0, Math.max(short.lastIndexOf(" "), 1)).replace(/[\s,;:.—–-]+$/u, "")}…`;
}

const clean = (label: string) => label.replace(/\s*\(\w+ ARTICLES?\)/gi, "").replace(/\s+/g, " ").trim();
/** A closing full stop goes, except an abbreviation's ("Matt. xiii. 19, etc."). */
function asTitle(words: string): string {
  const plain = words.replace(/((?:\p{L}{4,}|^[IVXLCDM]+)[)’”'"]*)\.$/u, "$1");
  // Of a long chapter in several sections, what tells the section stays: "…, continued (2)".
  const section = /(?:, (?:continued|after section \d+))?(?: · [^·]{1,25})?(?: \(\d+\))?$/.exec(plain)![0];
  return `${cut(plain.slice(0, plain.length - section.length), 120)}${section}`;
}

export interface ChapterNaming {
  /** "The Eighth Precept, on Fasting"; "Book II" when that is all there is. */
  name: string;
  /** "Chapter VIII", without the subject; null when the label gives no number. */
  place: string | null;
  /** The subject alone; null when there is none. */
  subject: string | null;
}

/** The names a chapter may take, shortest first. */
function names(label: string): ChapterNaming & { choices: string[] } {
  const found = places(label);
  const last = found.at(-1);
  const words = last ? label.slice(last.subject) : label;
  const subject = isSubject(words) ? words : null;
  if (!last || !subject) return { name: asTitle(label), place: last ? label : null, subject: last ? null : subject, choices: [asTitle(label)] };
  const before = /(?:^|[\s·,])(?:Letter|Epistle) [^\s]+$/.test(label.slice(0, last.end)) && /^To\s/.test(subject);
  const choices = [before ? `Letter to${subject.slice(2)}` : subject];
  found.toReversed().forEach((place, index, all) => {
    choices.push(label.slice(place.start));
    const previous = all[index + 1];
    if (previous && previous.subject < place.start) choices.push(label.slice(previous.subject));
  });
  choices.push(label);
  // The numbers, and any words before the first of them ("Life, Chapter XXIII").
  const opening = label.slice(0, found[0].start).replace(/[\s·,:.—]+$/u, "");
  return {
    name: "", subject, choices: [...new Set(choices.map(asTitle))],
    place: [opening, ...found.map((p) => label.slice(p.start, p.end))].filter(Boolean).join(", "),
  };
}

/** What a label alone decides, which is nearly all the work: kept per entry, so that it can
 *  be done ahead (`warmChapterNames`). */
type Read = ReturnType<typeof names> & { subjectTitle: string | null };
const readings = new WeakMap<TocEntry, Read>();

function read(entry: TocEntry): Read {
  let reading = readings.get(entry);
  if (!reading) {
    const own = names(clean(entry.chapter_label));
    readings.set(entry, reading = { ...own, subjectTitle: own.subject && asTitle(own.subject) });
  }
  return reading;
}

const SLICE_MS = 8;

/** Reads a book's labels a few at a time while the browser is idle, so that the first turn
 *  to another chapter does not wait for all of them: on a phone the Summa's take a second. */
export function warmChapterNames(chapters: TocEntry[]): void {
  if (named.has(chapters)) return;
  let next = 0;
  const slice = () => {
    const end = performance.now() + SLICE_MS;
    while (next < chapters.length && performance.now() < end) read(chapters[next++]);
    if (next < chapters.length) whenIdle(slice, 200, 16);
  };
  whenIdle(slice, 200, 16);
}

const named = new WeakMap<TocEntry[], Map<string, ChapterNaming>>();

/** Every chapter's name, no two alike. Kept per contents, since the Summa has 3,740. */
export function chapterNames(chapters: TocEntry[]): Map<string, ChapterNaming> {
  const known = named.get(chapters);
  if (known) return known;
  const all = chapters.map((entry) => ({ key: entry.chapter_key, at: 0, ...read(entry) }));
  for (let settled = false; !settled;) {
    settled = true;
    const groups = Map.groupBy(all, (one) => one.choices[one.at]);
    for (const group of groups.values()) {
      if (group.length < 2) continue;
      for (const one of group) if (one.at + 1 < one.choices.length) { one.at += 1; settled = false; }
    }
  }
  const seen = new Map<string, number>();
  for (const one of all) seen.set(one.choices[one.at], (seen.get(one.choices[one.at]) ?? 0) + 1);
  const nth = new Map<string, number>();
  const result = new Map(all.map((one) => {
    const name = one.choices[one.at];
    nth.set(name, (nth.get(name) ?? 0) + 1);
    return [one.key, { place: one.place, subject: one.subjectTitle, name: seen.get(name)! > 1 ? `${name} (${nth.get(name)})` : name }];
  }));
  named.set(chapters, result);
  return result;
}
