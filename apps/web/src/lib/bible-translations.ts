/** The default Bible. "CPDV" (the old stored default) and "douay-rheims" named
 * translations the corpus did not hold; a stored preference, saved draft or past search
 * may still carry them, and they mean this one. */
export const BIBLE_TRANSLATION = "WEB-C";
/** The reader's own choice: nobody is moved to it by an old label. */
export const DOUAY_RHEIMS = "DRA";
const OLD_TRANSLATION_ALIASES = new Set<unknown>(["CPDV", "douay-rheims"]);

/** The Bibles a reader can choose between, as the choice names them. */
export const BIBLE_TRANSLATIONS: readonly { readonly value: string; readonly label: string }[] = [
  { value: BIBLE_TRANSLATION, label: "World English Bible" },
  { value: DOUAY_RHEIMS, label: "Douay-Rheims" },
];

/** "WEB-C" for "WEB-C" or an old alias, "DRA" for "DRA"; null for anything else. */
export function canonicalTranslation(value: unknown): string | null {
  if (value === DOUAY_RHEIMS) return DOUAY_RHEIMS;
  return value === BIBLE_TRANSLATION || OLD_TRANSLATION_ALIASES.has(value) ? BIBLE_TRANSLATION : null;
}

/** "Douay-Rheims" for "DRA"; null for a code that is not one of the choices. */
export function translationName(code: string | null | undefined): string | null {
  return BIBLE_TRANSLATIONS.find(({ value }) => value === code)?.label ?? null;
}

/** The Bible a passage must be told by, "Douay-Rheims": null for the default one, whose
 *  passages have never named it, and for any other collection. */
export function namedBible(collection: string, translation: string | null | undefined): string | null {
  return collection === "bible" && translation === DOUAY_RHEIMS ? translationName(translation) : null;
}
