import { describe, expect, it } from "vitest";
import inventory from "./__fixtures__/library-inventory.json";
import { buildLibraryIndex, searchLibrary, tokenize } from "./library-search";
import { LIBRARY_ALIASES } from "./library-aliases";
import { libraryOrder } from "@/components/sources/SourcesPage";
import { canonicalDocuments } from "./collections";
import type { SourceDocument } from "./api";

// The fixture is the live Library as /v1/sources listed it on 16 Dec 2026 (1,016
// documents, in the API's order; ids replaced, only the fields the search reads). The
// index is built as the page builds it. The cases below are the regression benchmark:
// what people type, and what they should find.
const docs = libraryOrder(canonicalDocuments(inventory as unknown as SourceDocument[]));
const index = buildLibraryIndex(docs);
const titles = (query: string, collection = "all") => searchLibrary(index, query, collection).map((d) => d.title);

/** The first result. */
const TOP: [query: string, title: string][] = [
  // The brief's searches
  ["augustine confessions", "The Confessions of Saint Augustine"],
  ["Confessions Augustine", "The Confessions of Saint Augustine"],
  ["St Augustine", "The Confessions of Saint Augustine"],
  ["Saint Augustine", "The Confessions of Saint Augustine"],
  ["Augustine City of God", "City of God"],
  ["City God Augustine", "City of God"],
  ["St Thomas Aquinas", "Summa Theologiae"],
  ["Aquinas Summa", "Summa Theologiae"],
  ["Summa Theologica", "Summa Theologiae"],
  ["Summa Theologiae", "Summa Theologiae"],
  ["CCC", "Catechism of the Catholic Church"],
  ["Catechism Catholic Church", "Catechism of the Catholic Church"],
  ["Roman Catechism", "Catechism of the Council of Trent"],
  ["Council Trent", "Council of Trent"],
  ["Lumen Gentium", "Lumen Gentium"],
  ["Luman Gentium", "Lumen Gentium"],
  ["1 Cor", "1 Corinthians"],
  ["First Corinthians", "1 Corinthians"],
  ["Romans", "Romans"],
  // Titles, exact and while typing
  ["confessions", "The Confessions of Saint Augustine"],
  ["city of god", "City of God"],
  ["the city of god", "City of God"],
  ["city of g", "City of God"],
  ["lumen gen", "Lumen Gentium"],
  ["Gaudium et Spes", "Gaudium et Spes"],
  ["gaudium spes", "Gaudium et Spes"],
  ["Dei Verbum", "Dei Verbum"],
  ["Rerum Novarum", "Rerum Novarum"],
  ["rerum nov", "Rerum Novarum"],
  ["Humanae Vitae", "Humanae Vitae"],
  ["Fides et Ratio", "Fides et Ratio"],
  ["Laudato Si", "Laudato Si"],
  ["Laudato Si’", "Laudato Si"],
  ["Deus Caritas Est", "Deus Caritas Est"],
  ["Code of Canon Law", "Code of Canon Law (1983)"],
  ["canon law 1983", "Code of Canon Law (1983)"],
  ["Traditionis Custodes", "Traditionis Custodes"],
  ["Summorum Pontificum", "Summorum Pontificum"],
  ["Fiducia Supplicans", "Fiducia Supplicans"],
  ["Dignitas Infinita", "Dignitas Infinita"],
  ["Imitation of Christ", "Imitation of Christ"],
  ["Interior Castle", "The Interior Castle"],
  ["dark night of the soul", "The Dark Night of the Soul"],
  ["Story of a Soul", "The Story of a Soul"],
  ["The Everlasting Man", "The Everlasting Man"],
  ["Apologia pro vita sua", "Apologia pro Vita Sua"],
  ["Pensees", "Pensées"],
  ["Pensées", "Pensées"],
  ["Proslogium", "Proslogium"],
  ["Cur Deus Homo", "Cur Deus Homo"],
  ["Introduction to the Devout Life", "Introduction to the Devout Life"],
  ["Spiritual Exercises", "The Spiritual Exercises of St. Ignatius of Loyola"],
  ["City of God augustine", "City of God"],
  ["Enchiridion", "The Enchiridion"],
  ["Catechism of the Council of Trent", "Catechism of the Council of Trent"],
  ["Compendium", "Compendium of the Catechism of the Catholic Church"],
  // Councils and numbers
  ["Vatican I", "First Vatican Council"],
  ["Vatican 1", "First Vatican Council"],
  ["first vatican council", "First Vatican Council"],
  ["Nicaea", "Council of Nicaea"],
  ["Nicea", "Council of Nicaea"],
  ["Council of Nicea", "Council of Nicaea"],
  ["Second Council of Nicaea", "Second Council of Nicaea"],
  ["Nicaea II", "Second Council of Nicaea"],
  ["Lateran 4", "Fourth Lateran Council"],
  ["Lateran IV", "Fourth Lateran Council"],
  ["4th lateran", "Fourth Lateran Council"],
  ["Chalcedon", "Council of Chalcedon"],
  ["Constantinople III", "Third Council of Constantinople"],
  ["Ephesus", "Council of Ephesus"],
  // Initials of Church documents
  ["LG", "Lumen Gentium"],
  ["GS", "Gaudium et Spes"],
  ["HV", "Humanae Vitae"],
  ["RN", "Rerum Novarum"],
  ["CIC", "Code of Canon Law (1983)"],
  ["AG", "Ad Gentes"],
  ["C.C.C.", "Catechism of the Catholic Church"],
  ["L.G.", "Lumen Gentium"],
  // Bible books and abbreviations
  ["Genesis", "Genesis"],
  ["gen", "Genesis"],
  ["Gn", "Genesis"],
  ["Dt", "Deuteronomy"],
  ["1 Sam", "1 Samuel"],
  ["I Samuel", "1 Samuel"],
  ["1 Kgs", "1 Kings"],
  ["2 Kings", "2 Kings"],
  ["Ps", "Psalms"],
  ["Psalm", "Psalms"],
  ["Psalm 23", "Psalms"],
  ["Psalm 23.", "Psalms"],
  ["Psalm 23!", "Psalms"],
  ["John 1", "John"],
  ["1 John 1", "1 John"],
  ["Acts 2", "Acts"],
  ["Clement 96", "First Epistle to the Corinthians"],
  ["Song of Solomon", "Song of Songs"],
  ["Canticle of Canticles", "Song of Songs"],
  ["Ecclesiasticus", "Sirach"],
  ["Qoheleth", "Ecclesiastes"],
  ["Isa", "Isaiah"],
  ["Mt", "Matthew"],
  ["Matt", "Matthew"],
  ["Mk", "Mark"],
  ["Lk", "Luke"],
  ["Jn", "John"],
  ["John 3:16", "John"],
  ["1 Jn", "1 John"],
  ["First John", "1 John"],
  ["Rom", "Romans"],
  ["2 Tim", "2 Timothy"],
  ["Second Timothy", "2 Timothy"],
  ["Heb", "Hebrews"],
  ["Jas", "James"],
  ["Apocalypse", "Revelation"],
  ["Revelations", "Revelation"],
  ["Rev", "Revelation"],
  ["Phlm", "Philemon"],
  // Authors and their other names
  ["Chrysostom homilies matthew", "Homilies on the Gospel of Saint Matthew"],
  ["Little Flower", "The Story of a Soul"],
  ["Therese", "The Story of a Soul"],
  ["Thérèse of Lisieux", "The Story of a Soul"],
  ["Pascal", "Pensées"],
  ["Kempis", "Imitation of Christ"],
  ["Thomas a Kempis", "Imitation of Christ"],
  ["anselm proslogion", "Proslogium"],
  ["newman apologia", "Apologia pro Vita Sua"],
  ["chesterton everlasting", "The Everlasting Man"],
  ["Justin Martyr first apology", "The First Apology"],
  ["Irenaeus against heresies", "Against Heresies: Book I"],
  ["Shepherd of Hermas", "The Shepherd: Commandments"],
  ["Damascene orthodox faith", "An Exact Exposition of the Orthodox Faith"],
  ["Gregory of Nyssa making of man", "On the Making of Man"],
  ["Nyssen", "Letters of Gregory of Nyssa"],
  // Fixes from review
  ["First Vatican Concil", "First Vatican Council"],
  ["John 1:1", "John"],
  ["Ps 23:1-6", "Psalms"],
  ["Catechism Roman", "Catechism of the Council of Trent"],
  ["Gospel of John", "John"],
];

/** Results that must all be found, in any order, and the most that may be. */
const SET: [query: string, mustInclude: string[], atMost?: number][] = [
  ["aquinas", ["Summa Theologiae", "Catena Aurea: Gospel of Matthew"], 4],
  ["Council Trent", ["Council of Trent", "Catechism of the Council of Trent"], 2],
  ["trent", ["Council of Trent", "Catechism of the Council of Trent"], 2],
  ["constantinople", ["First Council of Constantinople", "Fourth Council of Constantinople"], 4],
  ["Augustine", ["City of God", "The Confessions of Saint Augustine", "On the Holy Trinity"]],
  ["teresa of avila", ["The Interior Castle", "The Way of Perfection"], 5],
  ["Teresa of Jesus", ["The Interior Castle", "The Life of St. Teresa of Jesus"], 5],
  ["theresa", ["The Interior Castle"]],
  ["Basil the Great", ["On the Holy Spirit", "The Hexaemeron"], 3],
  ["john of the cross", ["The Dark Night of the Soul", "The Ascent of Mount Carmel"], 5],
  ["chesterton", ["The Everlasting Man", "St. Francis of Assisi"], 3],
  ["GK Chesterton", ["The Everlasting Man"], 3],
  ["G K Chesterton", ["The Everlasting Man"], 3],
  ["John 1:1", ["John"], 1],
  ["G.K. Chesterton", ["The Everlasting Man"], 3],
  ["shepherd", ["The Shepherd: Visions"], 3],
  ["Ignatius of Loyola", ["The Spiritual Exercises of St. Ignatius of Loyola", "The Autobiography of St. Ignatius"], 2],
  ["ddf", ["Dignitas Infinita", "Fiducia Supplicans"], 15],
  ["dicastery", ["Dignitas Infinita"], 15],
  ["Encyclical", ["Rerum Novarum", "Humanae Vitae"]],
  ["motu proprio", ["Traditionis Custodes"]],
  ["Vatican II", ["Lumen Gentium", "Dei Verbum", "Gaudium et Spes", "Sacrosanctum Concilium", "Nostra Aetate"], 25],
  ["Vat II", ["Lumen Gentium", "Gaudium et Spes"], 25],
  ["Second Vatican Council", ["Lumen Gentium", "In Spiritu Sancto (closing of the council)"], 25],
  ["Jn", ["John", "1 John", "2 John", "3 John"], 4],
  ["1 Cor", ["1 Corinthians", "Homilies on the First Epistle to the Corinthians"]],
  ["psalms", ["Psalms", "Expositions on the Book of Psalms"]],
  // Real ambiguities: both readings are offered.
  ["On the Incarnation", ["On the Incarnation of the Word", "On the Incarnation of the Lord, Against Nestorius"]],
  ["DV", ["Dei Verbum", "Dominum et Vivificantem", "Donum Veritatis", "Donum Vitae"], 4],
  ["Ex", ["Exodus", "Ex Corde Ecclesiae"]],
  ["Augustin", ["City of God", "Augustinum Hipponensem"], 51],
  ["Vatican 2", ["Ad Gentes", "Lumen Gentium", "Inter Mirifica"], 25],
  ["Vatican English", ["Humanae Vitae", "Lumen Gentium"]],
  // Initials both documents share: both, in the Library's order.
  ["SC", ["Sapientiae Christianae", "Satis Cognitum", "Sacrosanctum Concilium"]],
  ["World English Bible, Catholic Edition", ["Genesis", "Revelation"], 73],
];

/** Every result is by one author (or names them). */
const BY: [query: string, author: string, count: number][] = [
  ["JP2", "Pope John Paul II", 71],
  ["JPII", "Pope John Paul II", 71],
  ["John Paul 2", "Pope John Paul II", 71],
  ["John Paul II", "Pope John Paul II", 71],
  ["Pope John Paul", "Pope John Paul II", 71],
  ["Wojtyla", "Pope John Paul II", 71],
  ["Benedict XVI", "Pope Benedict XVI", 18],
  ["Benedict 16", "Pope Benedict XVI", 18],
  ["B16", "Pope Benedict XVI", 18],
  ["Ratzinger", "Pope Benedict XVI", 18],
  ["Leo XIII", "Pope Leo XIII", 94],
  ["Leo 13", "Pope Leo XIII", 94],
  ["Pius X", "Pope Pius X", 17],
  ["Pius 10", "Pope Pius X", 17],
  ["Pope Francis", "Pope Francis", 43],
  ["Bergoglio", "Pope Francis", 43],
  ["Leo XIV", "Pope Leo XIV", 6],
  ["Chrysostom", "John Chrysostom", 34],
  ["John Chrysostom", "John Chrysostom", 34],
  ["Gregory of Nyssa", "Gregory of Nyssa", 15],
  ["Tertullian", "Tertullian", 14],
  ["Tertulian", "Tertullian", 14],
];

/** Nothing found: not in the Library, or nonsense. */
const NONE = [
  // "Gospel" is left out only of the Gospels' titles, "Letter" only of the Epistles'.
  "Gospel of Peter",
  "Gospel of Romans",
  "Letter of Genesis",
  "Divine Comedy",
  "Dante",
  "Didache",
  "Eusebius",
  "C.S. Lewis",
  "Mere Christianity",
  "Harry Potter",
  "zzzz",
  "qwerty",
  "Vatican 3",
  "Trent 2",
  "Leo XV",
  "John Paul I",
  "John XXII",
];

/** Results that must not appear: near misses a careless search would return. */
const NOT: [query: string, mustNotInclude: string[]][] = [
  // "rome" is inside "Jerome" and "Romestin" (a translator), but means neither.
  ["rome", ["Letters of St. Jerome", "Concerning Repentance"]],
  // Exact matches exist, so no typo matches ("grace" is not "trace" or "grade").
  ["grace", ["Of Patience"]],
  // "Vatican English" is how a translation is described, not the council.
  ["vatican 2", ["Humanae Vitae", "Fides et Ratio"]],
  // A Bible abbreviation finds Bible books, not every John.
  ["jn", ["Apologia pro Vita Sua", "Letters of Augustine"]],
  // Numbers match only exactly: Leo XIII is not Leo XIV.
  ["leo 13", ["Dilexi Te"]],
  ["Lateran 4", ["Fifth Lateran Council", "Third Lateran Council"]],
  // An epithet names one writer: Ignatius of Antioch is not Ignatius of Loyola.
  ["Ignatius of Antioch", ["The Spiritual Exercises of St. Ignatius of Loyola", "The Autobiography of St. Ignatius"]],
  // "Gospel of John" is the Gospel, not every John.
  ["Gospel of John", ["Apologia pro Vita Sua", "Letter to John of Jerusalem concerning Rufinus", "1 John"]],
];

describe("library search: the regression benchmark", () => {
  it.each(TOP)("%s → %s", (query, title) => {
    expect(titles(query)[0]).toBe(title);
  });

  it.each(SET)("%s finds %j", (query, mustInclude, atMost) => {
    const found = titles(query);
    for (const title of mustInclude) expect(found).toContain(title);
    if (atMost !== undefined) expect(found.length).toBeLessThanOrEqual(atMost);
  });

  it.each(BY)("%s lists the works of %s", (query, author, count) => {
    const found = searchLibrary(index, query);
    expect(found).toHaveLength(count);
    for (const doc of found) expect(doc.author).toContain(author);
  });

  it.each(NONE)("%s finds nothing", (query) => {
    expect(titles(query)).toEqual([]);
  });

  it.each(NOT)("%s does not find %j", (query, mustNotInclude) => {
    const found = titles(query);
    expect(found.length).toBeGreaterThan(0);
    for (const title of mustNotInclude) expect(found).not.toContain(title);
  });
});

describe("library search: behaviour", () => {
  it("ignores case, accents, apostrophes, punctuation and spacing", () => {
    const expected = titles("lumen gentium");
    for (const query of ["LUMEN GENTIUM", "  lumen   gentium ", "lumen-gentium", "lúmen gentium!"]) {
      expect(titles(query)).toEqual(expected);
    }
    expect(titles("mans perfection in righteousness")[0]).toBe("On Man’s Perfection in Righteousness");
    expect(titles("man's perfection")[0]).toBe("On Man’s Perfection in Righteousness");
  });

  it("reads Roman numerals, ordinals and figures as one number", () => {
    expect(tokenize("John Paul II")).toEqual(tokenize("john paul 2"));
    expect(tokenize("Second Vatican Council")).toEqual(tokenize("2nd vatican council"));
    expect(tokenize("Pius XII")).toEqual(["pius", "12"]);
    expect(tokenize("St. Thomas")).toEqual(["saint", "thomas"]);
  });

  it("keeps a document kind in the query ('John Paul II letter' is his letters)", () => {
    const found = searchLibrary(index, "John Paul II letter");
    expect(found.length).toBeGreaterThan(0);
    expect(found.length).toBeLessThan(71);
    for (const doc of found) {
      expect(doc.author).toBe("Pope John Paul II");
      expect(`${doc.title} ${doc.metadata?.genre ?? ""}`.toLowerCase()).toContain("letter");
    }
  });

  it("reads an alias in any order, also within a collection", () => {
    expect(titles("catechism roman", "catechism")[0]).toBe("Catechism of the Council of Trent");
  });

  it("keeps to the chosen collection", () => {
    expect(titles("trent", "catechism")).toEqual(["Catechism of the Council of Trent"]);
    expect(titles("romans", "bible")).toEqual(["Romans"]);
    expect(titles("lumen gentium", "papal")).toEqual([]);
  });

  it("orders equal matches as the Library does: collection, then Bible book order", () => {
    expect(titles("bible").slice(0, 3)).toEqual(["Genesis", "Exodus", "Leviticus"]);
    expect(titles("john", "bible")).toEqual(["John", "1 John", "2 John", "3 John"]);
  });

  it("is deterministic", () => {
    expect(titles("augustine")).toEqual(titles("augustine"));
    // Ties keep the Library's order, whatever order the index was built from within a
    // collection's given order: the same documents, in the same order, every time.
    const rebuilt = buildLibraryIndex([...docs]);
    expect(searchLibrary(rebuilt, "jp2").map((d) => d.title)).toEqual(titles("jp2"));
    // Equal matches (every Vatican II decree for "decree") come in Library order.
    const decrees = titles("decree", "councils");
    const libraryOrder = docs.filter((d) => decrees.includes(d.title)).map((d) => d.title);
    expect(decrees).toEqual(libraryOrder);
  });

  it("takes words that are also JavaScript object keys as words", () => {
    for (const query of ["constructor", "__proto__", "toString", "hasOwnProperty", "valueOf", "prototype"]) {
      expect(() => searchLibrary(index, query), query).not.toThrow();
    }
  });

  it("finds nothing for an empty or blank query", () => {
    expect(titles("")).toEqual([]);
    expect(titles("   ")).toEqual([]);
    expect(titles("!!")).toEqual([]);
  });

  it("allows typos only in longer words that match nothing exactly", () => {
    expect(titles("luman gentium")).toEqual(["Lumen Gentium"]);
    expect(titles("chrysostum").length).toBe(34);
    expect(titles("gentm")).toEqual(["Ad Sinarum Gentem"]);
    // Four letters or fewer: no typo tolerance.
    expect(titles("lumn")).toEqual([]);
    expect(titles("leo")).not.toContain("Letters of Gregory of Nyssa");
  });

  it("finds every document first by its own title", () => {
    const misses = docs
      .filter((doc) => searchLibrary(index, doc.title)[0]?.title !== doc.title)
      .map((doc) => doc.title);
    expect(misses).toEqual([]);
  }, 30_000); // 1,016 searches: about 2 s alone, longer on a busy machine

  it("keeps spaced letters apart when joining them finds nothing", () => {
    expect(titles("Pius X E Supremi")[0]).toBe("E Supremi");
    expect(titles("G K Chesterton")).toContain("The Everlasting Man");
  });

  it("composes fields, translations and numbers in any order (fresh review, loop 2)", () => {
    expect(titles("Vatican II constitution").sort()).toEqual(["Dei Verbum", "Gaudium et Spes", "Lumen Gentium", "Sacrosanctum Concilium"]);
    expect(titles("Council of Trent 19")[0]).toBe("Council of Trent");
    expect(titles("Benedict encyclical XVI").sort()).toEqual(titles("Benedict XVI encyclical").sort());
    expect(titles("Benedict XVI encyclical").length).toBeGreaterThan(0);
    expect(titles("Lumen Gentium Vatican English")[0]).toBe("Lumen Gentium");
    expect(titles("English Vatican").length).toBe(titles("Vatican English").length);
    expect(titles("Vatican II English").every((t) => titles("Vatican II").includes(t))).toBe(true);
    expect(titles("Vatican II English").length).toBeGreaterThan(0);
    expect(titles("Lumen Gentium Vatican II English")[0]).toBe("Lumen Gentium");
    expect(titles("World English").length).toBe(73);
    expect(titles("World English Bible").length).toBe(73);
    expect(titles("Constantinople II")).toEqual(["Second Council of Constantinople"]);
    expect(titles("World Engl").length).toBe(73);
    expect(titles("First Vatican Council #20")).toEqual(["First Vatican Council"]);
    expect(titles("#19")).toEqual(["Council of Trent"]);
    expect(titles("Constantinople #4", "councils")).toEqual([]);
    expect(titles("Vatican #1965")).toEqual(titles("Vatican 1965"));
    expect(titles("Vatican #1965").length).toBeGreaterThan(0);
    // "#" before any other number is punctuation.
    for (const [hashed, plain] of [["Catechism #2267", "Catechism 2267"], ["Canons #1399", "Canons 1399"]]) {
      expect(titles(hashed)).toEqual(titles(plain));
    }
    const npnf2 = docs.filter((d) => d.translation === "Nicene and Post-Nicene Fathers, Series II").length;
    const npnf1 = docs.filter((d) => d.translation === "Nicene and Post-Nicene Fathers, Series I").length;
    expect(npnf2).toBeGreaterThan(0);
    expect(titles("Nicene and Post-Nicene Fathers, Series II").length).toBe(npnf2);
    expect(titles("NPNF Series I").length).toBe(npnf1);
    expect(titles("I NPNF Series").length).toBe(npnf1);
    expect(titles("First Council of Constantinople NPNF Series II")).toEqual(["First Council of Constantinople"]);
    expect(titles("First Council of Constantinople NPNF Series I")).toEqual([]);
    expect(titles("First Council of Constantinople NPNF I Series")).toEqual([]);
    expect(titles("NPNF Series Augustine").length).toBeGreaterThan(0);
    expect(titles("First Vatican Council #20 #1965")).toEqual([]);
    expect(titles("First Vatican Council #1870 #20")).toEqual(["First Vatican Council"]);
    expect(titles("Third Lateran Council #1179 #11")).toEqual(["Third Lateran Council"]);
    expect(titles("NPNF Constantinople I, Series II")).toEqual(["First Council of Constantinople"]);
    expect(titles("NPNF 397 Series I").length).toBeGreaterThan(0);
    expect(titles("Against Heresies Book I Ante-Nicene Fathers").length).toBeGreaterThan(0);
    expect(titles("NPNF 397")).toEqual(titles("397 NPNF"));
    expect(titles("NPNF 397").length).toBeGreaterThan(0);
    expect(titles("Dei Ver")[0]).toBe("Dei Verbum");
    expect(titles("Ad Gent")[0]).toBe("Ad Gentes");
    expect(titles("John 1979")[0]).not.toBe("John");
    expect(titles("Augustine Hippo").length).toBeGreaterThan(5);
  });

  it("loop 3: word order, initials, typed letters, roles", () => {
    expect(titles("Verbum Dei")[0]).toBe("Dei Verbum");
    expect(titles("Trent Council")[0]).toBe("Council of Trent");
    expect(titles("P.O.").length).toBeLessThan(25);
    expect(titles("P.O.")).toContain("Presbyterorum Ordinis");
    expect(titles("Augustine Z")).toEqual([]);
    expect(titles("City of G")).toContain("City of God");
    expect(titles("Angelic Doctor Catena").length).toBe(3);
    expect(titles("Thomas Aquinas (compiler)").length).toBe(3);
    expect(titles("act", "bible")).toContain("Acts");
    expect(titles("PO").length).toBeLessThan(40);
    expect(titles("PO")[0]).toBe(titles("P.O.")[0]);
    expect(titles("Humanae Vitae a")).toContain("Humanae Vitae");
    expect(titles("2 John")[0]).toBe("2 John");
    expect(titles("2 John").length).toBeLessThan(5);
    expect(titles("Athenagoras VI")).toEqual([]);
    expect(titles("Leo Rerum Novarum XIII")).toContain("Rerum Novarum");
  });

  it("reads letters alone as initials, and a whole title before a citation", () => {
    expect(titles("A G")[0]).toBe("Ad Gentes");
    expect(titles("On Luke 10.22.")[0]).toBe("On Luke X. 22");
    expect(titles("On Luke 10.22", "church-fathers")[0]).toBe("On Luke X. 22");
    expect(titles("Luke 10:22")).toEqual(["Luke"]);
  });

  it("reads a citation with trailing punctuation", () => {
    expect(titles("John 1:1!")).toEqual(["John"]);
  });

  it("every alias leads somewhere in the Library", () => {
    for (const { from } of LIBRARY_ALIASES) {
      expect(searchLibrary(index, from).length, from).toBeGreaterThan(0);
    }
  });

  it("is fast enough to run on every keystroke", () => {
    // Every fourth benchmark query, typed a letter at a time: a few hundred searches.
    const queries = [...TOP.map(([q]) => q), ...SET.map(([q]) => q), ...NONE].filter((_, i) => i % 4 === 0);
    const start = performance.now();
    for (const query of queries) {
      for (let end = 1; end <= query.length; end += 1) searchLibrary(index, query.slice(0, end));
    }
    const perSearch = (performance.now() - start) / queries.reduce((n, q) => n + q.length, 0);
    // A loose bound, to catch a pathological regression without failing a busy CI
    // machine; a search measures about a millisecond.
    expect(perSearch).toBeLessThan(50);
  }, 30_000);
});

describe("Library search by a work's full title", () => {
  // Pohle and Preuss's volumes as the pipeline builds them: a short title, and the title
  // page's whole one in metadata.bibliography. Not in the live Library yet.
  const volume = (title: string, full_title?: unknown) => ({
    id: `pohle-${title}`, collection: "theologians", title, author: "Joseph Pohle, adapted by Arthur Preuss",
    year: 1913, translation: null, chunk_count: 10, reader_access: "full",
    metadata: { bibliography: full_title === undefined ? { publisher: "B. Herder" } : { full_title, publisher: "Nowhere Press" } },
  }) as unknown as SourceDocument;
  const added = [
    volume("Christology", "Christology: A Dogmatic Treatise on the Incarnation"),
    volume("Soteriology", "Soteriology: A Dogmatic Treatise on the Redemption"),
    volume("Eschatology", "Eschatology, or The Catholic Doctrine of the Last Things: A Dogmatic Treatise"),
    volume("Untitled Volume"),
    volume("Odd Volume", 7),
  ];
  const extended = buildLibraryIndex(libraryOrder([...docs, ...added]));
  const found = (query: string) => searchLibrary(extended, query).map((d) => d.title);

  it("finds a work by words only its full title has", () => {
    expect(found("Incarnation")).toContain("Christology");
    expect(found("incarn")).toContain("Christology");
    expect(found("treatise on the redemption")[0]).toBe("Soteriology");
    expect(found("Pohle last things")).toEqual(["Eschatology"]);
    expect(found("Christology: A Dogmatic Treatise on the Incarnation")[0]).toBe("Christology");
  });

  it("ranks a title that shows the words above a full title that hides them", () => {
    const results = found("On the Incarnation");
    expect(results[0]).toMatch(/incarnation/i);
    expect(results.indexOf("Christology")).toBeGreaterThan(0);
  });

  it("reads nothing else of the bibliography, and copes without a full title", () => {
    expect(found("Nowhere Press")).toEqual([]);
    expect(found("Untitled Volume")).toEqual(["Untitled Volume"]);
    expect(found("Odd Volume")).toEqual(["Odd Volume"]);
  });
});
