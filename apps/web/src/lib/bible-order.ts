// Canonical Catholic ordering of the 73 books, used to sort the Bible book grid
// (the /v1/sources API returns books alphabetically since they carry no year).
const BOOK_ORDER = [
  "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy",
  "Joshua", "Judges", "Ruth", "1 Samuel", "2 Samuel", "1 Kings", "2 Kings",
  "1 Chronicles", "2 Chronicles", "Ezra", "Nehemiah", "Tobit", "Judith",
  "Esther", "1 Maccabees", "2 Maccabees",
  "Job", "Psalms", "Proverbs", "Ecclesiastes", "Song of Songs", "Wisdom", "Sirach",
  "Isaiah", "Jeremiah", "Lamentations", "Baruch", "Ezekiel", "Daniel",
  "Hosea", "Joel", "Amos", "Obadiah", "Jonah", "Micah", "Nahum", "Habakkuk",
  "Zephaniah", "Haggai", "Zechariah", "Malachi",
  "Matthew", "Mark", "Luke", "John", "Acts", "Romans",
  "1 Corinthians", "2 Corinthians", "Galatians", "Ephesians", "Philippians",
  "Colossians", "1 Thessalonians", "2 Thessalonians", "1 Timothy", "2 Timothy",
  "Titus", "Philemon", "Hebrews", "James", "1 Peter", "2 Peter",
  "1 John", "2 John", "3 John", "Jude", "Revelation",
];
const BOOK_RANK: Record<string, number> = Object.fromEntries(BOOK_ORDER.map((name, i) => [name, i]));
export function bookRank(title: string): number {
  return BOOK_RANK[title] ?? BOOK_ORDER.length; // unknown titles sort to the end
}
