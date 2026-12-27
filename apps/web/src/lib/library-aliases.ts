/**
 * Library search aliases: other names people use for the documents and authors in the
 * Library. Each entry rewrites words in a search into the words the catalogue uses, and
 * the search keeps whichever reading ranks a document higher (`library-search.ts`). An
 * alias matches when all its words are in the search, in any order ("catechism roman").
 *
 * Rules for adding one:
 * - It names something the Library actually holds: a title, an author or a collection.
 * - It is a name in real use (a standard abbreviation, an alternative title, a common
 *   epithet), never a guess. Spelling mistakes are left to the typo tolerance.
 * - Write both sides in plain words; they go through the same normalization as the
 *   catalogue (case, accents, "St" for "Saint", Roman numerals and ordinals as numbers).
 *
 * Not listed because the search derives them itself:
 * - Roman numerals, ordinals and figures ("John Paul II", "Second", "2nd", "2").
 * - The initials of a Church document's title ("LG", "GS", "CCC", "HV"): see
 *   `INITIALS_COLLECTIONS` in library-search.ts.
 * - Prefixes while typing ("aug", "1 cor", "vat ii").
 */
export interface LibraryAlias {
  /** What someone may type. */
  from: string;
  /** The words the catalogue uses for it. */
  to: string;
  /** Only documents of this collection are read this way ("jn" is John's Gospel, not every John). */
  collection?: string;
  /** Only works by the writer `to` names exactly ("Ignatius of Antioch" is not Ignatius of Loyola). */
  byAuthor?: boolean;
}

export const LIBRARY_ALIASES: LibraryAlias[] = [
  // Catechisms and collections
  { from: "ccc", to: "catechism of the catholic church" },
  { from: "roman catechism", to: "catechism of the council of trent" },
  { from: "catechism of trent", to: "catechism of the council of trent" },
  { from: "tridentine catechism", to: "catechism of the council of trent" },
  { from: "cic", to: "code of canon law" },
  { from: "theologica", to: "theologiae" },
  { from: "npnf", to: "nicene and post nicene fathers" },
  { from: "cdf", to: "congregation for the doctrine of the faith" },
  { from: "ddf", to: "dicastery for the doctrine of the faith" },

  // Popes: shorthand and family names
  { from: "jp2", to: "pope john paul ii" },
  { from: "jpii", to: "pope john paul ii" },
  { from: "b16", to: "pope benedict xvi" },
  { from: "wojtyla", to: "pope john paul ii" },
  { from: "ratzinger", to: "pope benedict xvi" },
  { from: "bergoglio", to: "pope francis" },
  { from: "prevost", to: "pope leo xiv" },
  { from: "roncalli", to: "pope john xxiii" },
  { from: "montini", to: "pope paul vi" },
  { from: "pacelli", to: "pope pius xii" },

  // Saints and writers: the catalogue's name for them
  { from: "augustine of hippo", to: "augustine", byAuthor: true },
  { from: "ignatius of antioch", to: "ignatius", byAuthor: true },
  { from: "irenaeus of lyons", to: "irenaeus", byAuthor: true },
  { from: "irenaeus of lyon", to: "irenaeus", byAuthor: true },
  { from: "cyprian of carthage", to: "cyprian", byAuthor: true },
  { from: "ambrose of milan", to: "ambrose", byAuthor: true },
  { from: "athanasius of alexandria", to: "athanasius", byAuthor: true },
  { from: "basil the great", to: "basil", byAuthor: true },
  { from: "basil of caesarea", to: "basil", byAuthor: true },
  { from: "polycarp of smyrna", to: "polycarp", byAuthor: true },
  { from: "hippolytus of rome", to: "hippolytus", byAuthor: true },
  { from: "john damascene", to: "john of damascus", byAuthor: true },
  { from: "damascene", to: "john of damascus", byAuthor: true },
  { from: "gregory nazianzen", to: "gregory of nazianzus", byAuthor: true },
  { from: "nazianzen", to: "gregory of nazianzus", byAuthor: true },
  { from: "gregory the theologian", to: "gregory of nazianzus", byAuthor: true },
  { from: "nyssen", to: "gregory of nyssa", byAuthor: true },
  { from: "ephraim", to: "ephrem the syrian", byAuthor: true },
  { from: "anselm of canterbury", to: "anselm", byAuthor: true },
  { from: "francis of sales", to: "francis de sales", byAuthor: true },
  { from: "teresa of jesus", to: "teresa of avila", byAuthor: true },
  { from: "therese of the child jesus", to: "therese of lisieux", byAuthor: true },
  { from: "little flower", to: "therese of lisieux", byAuthor: true },
  { from: "angelic doctor", to: "thomas aquinas", byAuthor: true },
  { from: "cardinal newman", to: "john henry newman", byAuthor: true },
  { from: "gkc", to: "gk chesterton", byAuthor: true },

  // Bible books: standard abbreviations and other names. Prefixes ("gen", "rom",
  // "1 cor") already work, so only the ones that are not prefixes are listed.
  { from: "gn", to: "genesis", collection: "bible" },
  { from: "dt", to: "deuteronomy", collection: "bible" },
  { from: "jgs", to: "judges", collection: "bible" },
  { from: "kgs", to: "kings", collection: "bible" },
  { from: "jdt", to: "judith", collection: "bible" },
  { from: "ps", to: "psalms", collection: "bible" },
  { from: "qoheleth", to: "ecclesiastes", collection: "bible" },
  { from: "qoh", to: "ecclesiastes", collection: "bible" },
  { from: "song of solomon", to: "song of songs", collection: "bible" },
  { from: "canticle of canticles", to: "song of songs", collection: "bible" },
  { from: "canticles", to: "song of songs", collection: "bible" },
  { from: "ecclesiasticus", to: "sirach", collection: "bible" },
  { from: "isa", to: "isaiah", collection: "bible" },
  { from: "ezk", to: "ezekiel", collection: "bible" },
  { from: "dn", to: "daniel", collection: "bible" },
  { from: "mt", to: "matthew", collection: "bible" },
  { from: "mk", to: "mark", collection: "bible" },
  { from: "lk", to: "luke", collection: "bible" },
  { from: "jn", to: "john", collection: "bible" },
  { from: "jhn", to: "john", collection: "bible" },
  { from: "phlm", to: "philemon", collection: "bible" },
  { from: "phm", to: "philemon", collection: "bible" },
  { from: "jas", to: "james", collection: "bible" },
  { from: "pt", to: "peter", collection: "bible" },
  { from: "apocalypse", to: "revelation", collection: "bible" },
  { from: "apoc", to: "revelation", collection: "bible" },
  { from: "revelations", to: "revelation", collection: "bible" },
];
