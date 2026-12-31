/**
 * Library search: finds and ranks the Library's documents for what someone types.
 *
 * Deterministic and in memory: `buildLibraryIndex` prepares the catalogue once, and
 * `searchLibrary` scores every document against the query (about a thousand documents;
 * a search takes a millisecond or two). No network, no model.
 *
 * How a query matches:
 * - Text is compared without case, accents, apostrophes or punctuation; "St" reads as
 *   "Saint" and dotted initials as one word ("C.C.C." is "ccc"). Roman numerals,
 *   ordinals and figures are one thing: "II", "2nd", "Second" and "2" all read as 2.
 * - Every word that carries meaning must match somewhere in the document: its title (and
 *   the title page's full title, where the Library shows a short one), author, council,
 *   pope, collection, kind, issuing office, year or translator, in any order. Small words
 *   ("of", "the", "saint", "de") are optional: they help the ranking and never exclude.
 *   "Gospel", "epistle", "letter" and "book" are optional only for a Bible book, whose
 *   title leaves them out ("Gospel of John" is John).
 * - A number next to a word must match in the same field as that word: "John Paul I" is
 *   not John Paul II's "A Concilio Constantinopolitano I". Years stand alone.
 * - A word matches a catalogue word exactly, or as its beginning while typing. A word
 *   nothing matches that way may match inside a word (four letters or more) or with a
 *   typo (five letters or more); a query that still finds nothing is tried once more
 *   with typos allowed for every word ("First Vatican Concil").
 * - Aliases (`library-aliases.ts`) rewrite other names into the catalogue's words; a
 *   Church document's initials ("LG", "GS", "CCC") find it; a translation's whole name
 *   ("Vatican English") finds the documents in it.
 * - "John 3:16", "Psalm 23": a chapter or verse is not in the catalogue, so the search
 *   looks for the Bible book, in each translation, the first listed first.
 *
 * Ranking: a title equal to the query first, then titles that begin with it, then
 * documents whose title holds every word, then matches in the full title, the author and
 * the other fields; partial and approximate matches count for less than exact ones. Ties
 * keep the order the Library was given (the page's: collection, then Bible book order or date).
 */
import type { SourceDocument } from "./api";
import { formatTranslation } from "./attribution";
import { COLLECTIONS, getCollectionMeta } from "./collections";
import { LIBRARY_ALIASES } from "./library-aliases";

/** Words that are optional in a query: they add to the score but never exclude. */
const OPTIONAL_WORDS = new Set([
  "a", "an", "and", "the", "of", "on", "in", "to", "for", "by", "at", "from", "with",
  "saint", "saints",
  "de", "di", "da", "du", "des", "la", "le", "von", "van",
]);
/** Kinds of writing a Bible book's title leaves out; required for any other document. */
const BIBLE_KIND_WORDS = new Set(["gospel", "epistle", "letter", "book"]);
const GOSPELS = new Set(["matthew", "mark", "luke", "john"]);
const EPISTLES = new Set([
  "romans", "1 corinthians", "2 corinthians", "galatians", "ephesians", "philippians", "colossians",
  "1 thessalonians", "2 thessalonians", "1 timothy", "2 timothy", "titus", "philemon", "hebrews",
  "james", "1 peter", "2 peter", "1 john", "2 john", "3 john", "jude",
]);

/** The kind words a Bible book's title leaves out: "Gospel of John", "Letter to the Romans". */
function bibleKinds(titleCore: string): Set<string> {
  if (GOSPELS.has(titleCore)) return new Set(["gospel", "book"]);
  if (EPISTLES.has(titleCore)) return new Set(["epistle", "letter", "book"]);
  return new Set(["book"]);
}

/** Collections whose documents are cited by the initials of their (mostly Latin) title. */
const INITIALS_COLLECTIONS = new Set(["papal", "councils", "church-law", "roman-curia", "catechism"]);
/** Words left out of initials: "Gaudium et Spes" is GS. */
const INITIALS_SKIP = new Set([...OPTIONAL_WORDS, ...BIBLE_KIND_WORDS, "et"]);

/** Words of a translation line that say nothing on their own ("Vatican English"). */
const TRANSLATION_SKIP = new Set([
  "vatican", "english", "translation", "translated", "translator", "revised", "edited", "edition",
  "series", "version", "revision", "unofficial", "with", "by", "and", "the", "of", "in", "bible", "catholic",
]);

const ORDINALS = new Map(Object.entries({
  first: "1", second: "2", third: "3", fourth: "4", fifth: "5", sixth: "6", seventh: "7",
  eighth: "8", ninth: "9", tenth: "10", eleventh: "11", twelfth: "12", thirteenth: "13",
  fourteenth: "14", fifteenth: "15", sixteenth: "16", seventeenth: "17", eighteenth: "18",
  nineteenth: "19", twentieth: "20", thirtieth: "30",
}));
const ROMAN = /^(x{0,3})(ix|iv|v?i{0,3})$/;
const ROMAN_DIGIT = new Map([["i", 1], ["v", 5], ["x", 10]]);

function romanValue(token: string): number | null {
  if (!token || !ROMAN.test(token)) return null;
  let total = 0;
  for (let i = 0; i < token.length; i += 1) {
    const value = ROMAN_DIGIT.get(token[i])!;
    const next = ROMAN_DIGIT.get(token[i + 1]) ?? 0;
    total += value < next ? -value : value;
  }
  return total;
}

/** One word in its comparable form. */
function canonicalToken(token: string): string {
  if (token === "st" || token === "sts") return "saint";
  const ordinalWord = ORDINALS.get(token);
  if (ordinalWord) return ordinalWord;
  const ordinal = /^(\d+)(st|nd|rd|th)$/.exec(token);
  if (ordinal) return String(Number(ordinal[1]));
  const roman = romanValue(token);
  if (roman !== null) return String(roman);
  if (/^\d+$/.test(token)) return String(Number(token));
  return token;
}

/** Text as comparable words: lower case, no accents, apostrophes or punctuation. */
export function tokenize(text: string | null | undefined): string[] {
  if (!text) return [];
  const plain = text
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/æ/g, "ae")
    .replace(/œ/g, "oe")
    .replace(/[’'‘`´ʼ]/g, "")
    // Dotted initials are one word: "C.C.C." is "ccc", "G. K." is "gk".
    .replace(/\b([a-z])\.\s*(?=[a-z](?:\.|\b))/g, "$1")
    .replace(/&/g, " and ")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
  return plain ? plain.split(" ").map(canonicalToken) : [];
}

/** The query with spaced initials joined ("G K Chesterton" as "GK Chesterton"), or null. */
function joinedInitials(query: string): string | null {
  const joined = query.replace(/\b([a-z])\s+(?=[a-z]\b)/gi, "$1");
  return joined === query ? null : joined;
}

const isNumber = (token: string) => /^\d+$/.test(token);
/** A number that is a year: it stands alone, not with the word beside it. */
const isYear = (token: string) => isNumber(token) && Number(token) >= 100;
const core = (tokens: string[]) => tokens.filter((token) => !OPTIONAL_WORDS.has(token));

interface Field {
  weight: number;
  tokens: string[];
  /** Matches whole words only: no prefixes, typos or parts of words. */
  exactOnly?: boolean;
  /** The translation's names: where "Series N" must find its number. */
  translation?: boolean;
  /** People's names, where a number belongs to the name before it ("Paul VI"). */
  names?: boolean;
}

interface IndexedDocument {
  doc: SourceDocument;
  fields: Field[];
  bible: boolean;
  /** The kind words this document's title may leave out (a Bible book's). */
  kinds: Set<string>;
  titleCore: string;
  /** Every word of the title, small ones included. */
  titleFull: string;
  titleTokens: Set<string>;
  authorCore: string;
  initials: string | null;
  /** The translation's full names, as word strings, for a search by translation. */
  translationNames: string[];
  order: number;
}

export interface LibraryIndex {
  documents: IndexedDocument[];
  /** Every word in the catalogue, for resolving a query word once per search. */
  vocabulary: string[];
}

const WEIGHT = {
  title: 10,
  initials: 10,
  author: 7,
  council: 4,
  pope: 4,
  collection: 3,
  kind: 3,
  issuer: 3,
  year: 3,
  translation: 2,
  /** Above the author, so a full title's words outrank a passing match elsewhere. */
  fullTitle: 8,
} as const;

function metadataText(doc: SourceDocument, key: string): string | null {
  const value = doc.metadata?.[key];
  return typeof value === "string" ? value : null;
}

/**
 * The title page's whole title, for a work the Library shows under a short one:
 * "Christology: A Dogmatic Treatise on the Incarnation" is shown as "Christology".
 */
function fullTitle(doc: SourceDocument): string | null {
  const bibliography = doc.metadata?.bibliography;
  if (typeof bibliography !== "object" || bibliography === null) return null;
  const value = (bibliography as Record<string, unknown>).full_title;
  return typeof value === "string" ? value : null;
}

/**
 * Which ecumenical council a council is (Trent is the 19th), as the Library shows it.
 * Only for a council whose name carries no number: "Constantinople II" is the Second
 * Council of Constantinople, not the First, which was the second ecumenical council.
 */
function councilNumber(doc: SourceDocument): string | null {
  if (tokenize(doc.title).some(isNumber)) return null;
  const value = doc.metadata?.council_number;
  return typeof value === "number" || (typeof value === "string" && /^\d+$/.test(value)) ? String(Number(value)) : null;
}

function initialsOf(doc: SourceDocument): string | null {
  if (!INITIALS_COLLECTIONS.has(doc.collection)) return null;
  const words = tokenize(doc.title.replace(/\([^)]*\)/g, " ")).filter((t) => !INITIALS_SKIP.has(t) && !isNumber(t));
  return words.length >= 2 ? words.map((w) => w[0]).join("") : null;
}

/**
 * Prepares the catalogue for searching. Within a collection, documents keep the order
 * given, which breaks ties between equal matches: pass them in the Library's order.
 */
export function buildLibraryIndex(docs: SourceDocument[]): LibraryIndex {
  const vocabulary = new Set<string>();
  const collectionRank = new Map(COLLECTIONS.map((c, i) => [c.key, i]));
  const sorted = docs
    .map((doc, given) => ({ doc, given }))
    .sort((a, b) => ((collectionRank.get(a.doc.collection) ?? 99) - (collectionRank.get(b.doc.collection) ?? 99))
      || a.given - b.given);
  const documents = sorted.map(({ doc }, order): IndexedDocument => {
    const title = tokenize(doc.title);
    const author = tokenize(doc.author);
    // A role in brackets ("Thomas Aquinas (compiler)") is not part of the name.
    const authorName = tokenize(doc.author?.replace(/\([^)]*\)/g, " "));
    const pope = metadataText(doc, "pope");
    const genre = metadataText(doc, "genre");
    const translations = [...new Set([doc.translation, formatTranslation(doc.translation)])]
      .filter((t): t is string => Boolean(t));
    const fields: Field[] = [
      // A council named without an ordinal is also known by its number ("Trent 19").
      { weight: WEIGHT.title, tokens: councilNumber(doc) ? [...title, councilNumber(doc)!] : title },
      { weight: WEIGHT.fullTitle, tokens: tokenize(fullTitle(doc)) },
      { weight: WEIGHT.author, tokens: author, names: true },
      { weight: WEIGHT.council, tokens: tokenize(metadataText(doc, "council")) },
      { weight: WEIGHT.pope, tokens: pope && pope !== doc.author ? tokenize(pope) : [], names: true },
      { weight: WEIGHT.collection, tokens: tokenize(getCollectionMeta(doc.collection)?.label) },
      { weight: WEIGHT.kind, tokens: [...tokenize(genre?.replace(/-/g, " ")), ...tokenize(metadataText(doc, "document_type"))] },
      { weight: WEIGHT.issuer, tokens: tokenize(metadataText(doc, "issuer_label")) },
      { weight: WEIGHT.year, tokens: doc.year ? [String(doc.year)] : [] },
      {
        weight: WEIGHT.translation,
        // Numbers stay, so "Series II" pairs with the series' name like any number.
        tokens: translations.flatMap((t) => tokenize(t)).filter((t) => !TRANSLATION_SKIP.has(t)),
        exactOnly: true,
        translation: true,
      },
    ];
    for (const field of fields) for (const token of field.tokens) vocabulary.add(token);
    return {
      doc,
      fields,
      bible: doc.collection === "bible",
      kinds: doc.collection === "bible" ? bibleKinds(core(title).join(" ")) : new Set(),
      titleCore: core(title).join(" "),
      titleFull: title.join(" "),
      titleTokens: new Set(title),
      authorCore: core(authorName).join(" "),
      initials: initialsOf(doc),
      translationNames: translations.map((t) => core(tokenize(t)).join(" ")),
      order,
    };
  });
  return { documents, vocabulary: [...vocabulary] };
}

/** Damerau–Levenshtein distance, stopping once it exceeds `max`. */
function editDistance(a: string, b: string, max: number): number {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  const rows: number[][] = [];
  for (let i = 0; i <= a.length; i += 1) {
    rows.push(new Array(b.length + 1).fill(0));
    rows[i][0] = i;
  }
  for (let j = 0; j <= b.length; j += 1) rows[0][j] = j;
  for (let i = 1; i <= a.length; i += 1) {
    let rowMin = Infinity;
    for (let j = 1; j <= b.length; j += 1) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      let value = Math.min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        value = Math.min(value, rows[i - 2][j - 2] + 1);
      }
      rows[i][j] = value;
      rowMin = Math.min(rowMin, value);
    }
    if (rowMin > max) return max + 1;
  }
  return rows[a.length][b.length];
}

const QUALITY = { exact: 1, prefix: 0.75, fuzzy: 0.5, infix: 0.4, fuzzy2: 0.3 } as const;

/** Marks a one-letter word still being typed ("city of g"): optional, matched as a prefix. */
const PARTIAL = "\u0000";

/**
 * How well each catalogue word matches one query word (absent: not at all). `loose`
 * allows typos even when the word matches something exactly or as a prefix.
 */
function resolveWord(word: string, vocabulary: string[], loose: boolean): Map<string, number> {
  const matches = new Map<string, number>();
  if (word.startsWith(PARTIAL)) {
    const letter = word.slice(PARTIAL.length);
    for (const token of vocabulary) if (token.startsWith(letter)) matches.set(token, QUALITY.prefix);
    return matches;
  }
  if (isNumber(word)) {
    matches.set(word, QUALITY.exact);
    return matches;
  }
  for (const token of vocabulary) {
    if (token === word) matches.set(token, QUALITY.exact);
    else if (word.length >= 2 && token.startsWith(word)) matches.set(token, QUALITY.prefix);
  }
  // Looser readings only for a word nothing else matches: "rome" must not find Jerome.
  if (matches.size === 0 || loose) {
    const max = word.length >= 8 ? 2 : 1;
    for (const token of vocabulary) {
      if (isNumber(token) || matches.has(token)) continue;
      if (word.length >= 4 && token.includes(word)) matches.set(token, QUALITY.infix);
      else if (word.length >= 5) {
        // A second typo is a weaker match than one.
        const distance = editDistance(word, token, max);
        if (distance <= max) matches.set(token, distance === 1 ? QUALITY.fuzzy : QUALITY.fuzzy2);
      }
    }
  }
  matches.set(word, QUALITY.exact);
  return matches;
}

interface PreparedAlias {
  from: string[];
  to: string[];
  collection?: string;
  byAuthor: boolean;
}

const ALIASES: PreparedAlias[] = LIBRARY_ALIASES.map(({ from, to, collection, byAuthor }) => ({
  // Matched on its significant words: "Augustine Hippo" is "Augustine of Hippo".
  from: core(tokenize(from)).length > 0 ? core(tokenize(from)) : tokenize(from),
  to: tokenize(to), collection, byAuthor: byAuthor ?? false,
}));

/** One way of reading the query: its words, and where an alias limits it. */
interface Reading {
  words: string[];
  collection?: string;
  /** The document's author, as words, when an alias names one writer. */
  author?: string;
}

/** Whether every word of `alias` is in the query, in any order. */
const aliasIn = (tokens: string[], alias: PreparedAlias) => alias.from.every((word) => tokens.includes(word));

/** The query with the alias's words replaced by its catalogue words, where the first stood. */
function applyAlias(tokens: string[], alias: PreparedAlias): string[] {
  if (!aliasIn(tokens, alias)) return tokens;
  const at = tokens.findIndex((token) => alias.from.includes(token));
  const before = tokens.slice(0, at);
  const after = tokens.slice(at).filter((token) => !alias.from.includes(token));
  return [...before, ...alias.to, ...after];
}

/** The query as typed, and as each alias it contains (and all of them together) reads it. */
function readings(tokens: string[]): Reading[] {
  const found = ALIASES.filter((alias) => aliasIn(tokens, alias));
  const scoped = (aliases: PreparedAlias[], words: string[]): Reading => {
    const authors = [...new Set(aliases.filter((a) => a.byAuthor).map((a) => core(a.to).join(" ")))];
    return {
      words,
      collection: aliases.map((a) => a.collection).find(Boolean),
      // Two writers at once ("augustine of hippo nyssen") is no one's work.
      author: authors.length === 1 ? authors[0] : authors.length > 1 ? "\u0000" : undefined,
    };
  };
  const result: Reading[] = [{ words: tokens }];
  for (const alias of found) result.push(scoped([alias], applyAlias(tokens, alias)));
  if (found.length > 1 && new Set(found.map((a) => a.collection).filter(Boolean)).size <= 1) {
    result.push(scoped(found, found.reduce(applyAlias, tokens)));
  }
  const seen = new Set<string>();
  return result.filter((reading) => {
    const key = `${reading.collection ?? ""}|${reading.author ?? ""}|${reading.words.join(" ")}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

type Resolved = Map<string, Map<string, number>>;

function scoreReading(entry: IndexedDocument, reading: Reading, resolved: Resolved): number {
  if (reading.collection && entry.doc.collection !== reading.collection) return 0;
  if (reading.author !== undefined && entry.authorCore !== reading.author) return 0;
  const isPartial = (token: string) => token.startsWith(PARTIAL);
  const isOptional = (token: string) => OPTIONAL_WORDS.has(token) || isPartial(token)
    || entry.kinds.has(token);
  let required = reading.words.filter((token) => !isOptional(token));
  let optional = reading.words.filter(isOptional);
  if (required.length === 0) {
    // Only small words ("the", "a"): they are what was asked for.
    required = optional.filter((token) => !isPartial(token));
    optional = optional.filter(isPartial);
    if (required.length === 0) return 0;
  }

  // Two or more words of a translation's name ("Vatican English", "World English", in
  // any order) are answered by it; they still count for the rest of the query, so
  // "Vatican II English" needs Vatican II.
  let translated = new Set<string>();
  for (const name of entry.translationNames) {
    const words = new Set(name.split(" "));
    // The last word may still be being typed ("World Engl").
    const last = reading.words[reading.words.length - 1];
    const named = required.filter((word) => words.has(word)
      || (word === last && word.length >= 2 && [...words].some((w) => w.startsWith(word))));
    if (new Set(named).size < 2) continue;
    translated = new Set(named);
    break;
  }
  const translationBonus = translated.size > 0 ? 2 : 0;

  /** The word's best score, and the fields (by position) it matched in. */
  const match = (word: string): [number, Set<number>] => {
    const matches = resolved.get(word)!;
    let best = 0;
    const fields = new Set<number>();
    entry.fields.forEach((field, position) => {
      for (const token of field.tokens) {
        const quality = matches.get(token);
        if (!quality || (field.exactOnly && token !== word)) continue;
        best = Math.max(best, field.weight * quality);
        fields.add(position);
      }
    });
    if (entry.initials !== null && entry.initials === word) best = Math.max(best, WEIGHT.initials);
    return [best, fields];
  };

  let score = 0;
  const matchedFields = new Map<string, Set<number>>();
  for (const word of required) {
    const [best, fields] = match(word);
    if (best === 0 && !translated.has(word)) return 0;
    score += best;
    matchedFields.set(word, fields);
  }
  // A number must sit in the same field as another word of the query ("Benedict XVI",
  // in any order), unless it is the document's year ("Clement 96").
  const words = required.filter((word) => !isNumber(word));
  // "Series I" (or "I Series") names an edition: that number is the translation's, not
  // the title's.
  // One number per "Series": the one after it, else the one before.
  for (let i = 0; i < reading.words.length; i += 1) {
    if (reading.words[i] !== "series") continue;
    const after = reading.words[i + 1];
    const before = reading.words[i - 1];
    const edition = after !== undefined && isNumber(after) ? after
      : before !== undefined && isNumber(before) ? before : null;
    if (edition === null || !matchedFields.has(edition)) continue;
    if (![...matchedFields.get(edition)!].some((field) => entry.fields[field].translation)) return 0;
  }
  for (const word of required) {
    if (!isNumber(word) || isYear(word) || String(entry.doc.year) === word) continue;
    if (words.length === 0) continue;
    const own = matchedFields.get(word)!;
    // In a name the number belongs to the name just before it: "Paul VI", not "John VI"
    // for "Pope John Paul II"; the query may hold the two in any order.
    const pairs = (other: string, field: number) => {
      const { tokens, names } = entry.fields[field];
      if (!names) return true;
      const otherMatches = resolved.get(other)!;
      return tokens.some((token, k) => token === word && k > 0 && otherMatches.has(tokens[k - 1]));
    };
    if (!words.some((other) => [...matchedFields.get(other)!].some((field) => own.has(field) && pairs(other, field)))) return 0;
  }
  for (const word of optional) {
    const [best] = match(word);
    // A letter still being typed ("City of G") must start some word of the document.
    if (best === 0 && isPartial(word) && !OPTIONAL_WORDS.has(word.slice(PARTIAL.length))) return 0;
    score += best * 0.2;
  }

  const query = required.join(" ");
  if (entry.titleCore === query) score += 40;
  // Every word of the title, in another order ("Verbum Dei", "Trent Council").
  else if (required.length > 1 && [...required].sort().join(" ") === entry.titleCore.split(" ").sort().join(" ")) score += 30;
  // The title's opening words, the last perhaps still being typed ("Dei Ver"). One
  // word alone must be whole: "ag" is Ad Gentes's initials, not the start of "Agnes".
  else if (entry.titleCore.startsWith(required.length > 1 ? query : `${query} `)) score += 15;
  else if (required.length > 1 && ` ${entry.titleCore} `.includes(` ${query} `)) score += 8;
  if (required.every((word) => entry.titleTokens.has(word))) score += 10;
  if (entry.authorCore === query) score += 12;
  return score + translationBonus;
}

/** "John 3:16", "Ps 23:1-6": the book, then a chapter and verse. */
const CHAPTER_AND_VERSE = /^(.*?[a-z].*?)\s*\d+\s*[:.]\s*\d+(?:\s*[-–]\s*\d+)?[^a-z0-9]*$/i;

/**
 * The documents matching `query`, best first, within `collection` ("all" for every one).
 * An empty query returns nothing: the Library shows its sections instead.
 */
export function searchLibrary(index: LibraryIndex, query: string, collection = "all"): SourceDocument[] {
  // "#20", as the Library labels a council: its number among the ecumenical councils.
  // "#1965" is a year: "#" is only punctuation there.
  const hashed = [...query.matchAll(/#\s*(\d+)/g)].find((m) => Number(m[1]) < 100);
  if (hashed) {
    const number = String(Number(hashed[1]));
    const at = hashed.index ?? 0;
    const rest = `${query.slice(0, at)} ${query.slice(at + hashed[0].length)}`;
    const ofNumber = (doc: SourceDocument) => String(Number(doc.metadata?.council_number)) === number;
    const candidates = tokenize(rest).length === 0
      ? index.documents.map((entry) => entry.doc).filter((doc) => collection === "all" || doc.collection === collection)
      : searchLibrary(index, rest, collection);
    // A council lookup ("Constantinople #4") is strict: only that number. Elsewhere "#"
    // is punctuation: "Catechism #2267", "Canons #1399".
    const councilLookup = candidates.some((doc) => doc.metadata?.council_number != null);
    if (councilLookup) return candidates.filter(ofNumber);
    return searchLibrary(index, query.replace(/#/g, " "), collection);
  }
  const bibleAllowed = collection === "all" || collection === "bible";
  const tokens = tokenize(query);
  if (tokens.length === 0) return [];
  // A title that is the whole query, word for word ("On Luke X. 22", "On Luke 10.22"),
  // outranks a citation or an inferred chapter; "Luke 10:22" is still the citation.
  const wholeTitle = tokens.join(" ");
  const titled = index.documents.some((entry) => entry.titleFull === wholeTitle
    && (collection === "all" || entry.doc.collection === collection));
  const reference = titled ? null : CHAPTER_AND_VERSE.exec(query);
  if (reference) {
    if (!bibleAllowed) return [];
    const books = bibleBooks(index, tokenize(reference[1]));
    return books.length > 0 ? books : searchLibrary(index, reference[1], "bible");
  }

  // The query as typed, and with spaced initials joined: "Pius X E Supremi" must keep
  // its letters apart, "G K Chesterton" join them. Letters alone ("A G") are initials.
  const joined = joinedInitials(query);
  const lettersOnly = /^\s*[a-z](\s+[a-z])+\s*$/i.test(query);
  const typings = joined ? (lettersOnly ? [tokenize(joined)] : [tokens, tokenize(joined)]) : [tokens];
  // A book and a chapter in figures ("John 1", "Psalm 23"): the book named first.
  // Arabic figures only, and only the Bible: "John XXII" and "Vatican 3" are not books.
  let end = tokens.length;
  while (end > 0 && isNumber(tokens[end - 1])) end -= 1;
  // No book has more than 150 chapters: "John 1979" is a year.
  const chapter = /\d[^a-z0-9]*$/i.test(query) && bibleAllowed && end > 0 && end < tokens.length
    && Number(tokens[tokens.length - 1]) <= 150;
  const books = chapter && !titled ? bibleBooks(index, tokens.slice(0, end)) : [];

  let found = rank(index, typings, collection, false);
  if (found.length === 0) found = rank(index, typings, collection, true);
  // Typed alone, a document's initials ("P.O.", "PO") list those documents and titles
  // starting with the letters ("act": Acts), not every name that starts with them ("Pope").
  const initials = typings.map((typed) => typed.join(" ")).find((word) => /^[a-z]{2,4}$/.test(word)
    && index.documents.some((entry) => entry.initials === word
      && (collection === "all" || entry.doc.collection === collection))
    // "Ps", "Dt": an alias's own word keeps its alias.
    && !ALIASES.some((alias) => alias.from.length === 1 && alias.from[0] === word));
  if (initials) {
    const keep = new Set(index.documents
      .filter((entry) => entry.initials === initials || [...entry.titleTokens].some((t) => t.startsWith(initials)))
      .map((entry) => entry.doc));
    found = found.filter((doc) => keep.has(doc));
  }
  if (found.length === 0 && chapter) found = rank(index, [tokens.slice(0, end)], "bible", false);
  return [...books, ...found.filter((doc) => !books.includes(doc))];
}

/** The Bible book these words name exactly ("1 John", "Jn", "Gospel of Mark"), if any, in
 *  each translation, in the Library's order. */
function bibleBooks(index: LibraryIndex, tokens: string[]): SourceDocument[] {
  for (const reading of readings(tokens)) {
    if (reading.collection && reading.collection !== "bible") continue;
    const words = core(reading.words);
    const named = index.documents.filter((entry) => entry.bible
      && words.filter((word) => !entry.kinds.has(word)).join(" ") === entry.titleCore);
    if (named.length > 0) return named.map((entry) => entry.doc);
  }
  return [];
}

function rank(index: LibraryIndex, typings: string[][], collection: string, loose: boolean): SourceDocument[] {
  const allReadings = typings.flatMap((typed) => {
    const last = typed[typed.length - 1];
    const tokens = typed.length > 1 && last.length === 1 && !isNumber(last)
      ? [...typed.slice(0, -1), `${PARTIAL}${last}`]
      : typed;
    return readings(tokens);
  });
  const resolved: Resolved = new Map();
  for (const reading of allReadings) {
    for (const word of reading.words) {
      if (!resolved.has(word)) resolved.set(word, resolveWord(word, index.vocabulary, loose));
    }
  }
  const scored: { entry: IndexedDocument; score: number }[] = [];
  for (const entry of index.documents) {
    if (collection !== "all" && entry.doc.collection !== collection) continue;
    let best = 0;
    for (const reading of allReadings) best = Math.max(best, scoreReading(entry, reading, resolved));
    if (best > 0) scored.push({ entry, score: best });
  }
  scored.sort((a, b) => b.score - a.score || a.entry.order - b.entry.order);
  return scored.map(({ entry }) => entry.doc);
}
