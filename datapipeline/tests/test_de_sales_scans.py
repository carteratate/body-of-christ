"""Francis de Sales's works from scanned editions (5.6c): the adapter,
`ingest/de_sales_scans.py`. The last test reads the frozen text and skips without it."""
import pytest

from headings import problems
from ingest import de_sales_scans as D
from ocr.fixes import TEXTS_DIR

CC = D.CATHOLIC_CONTROVERSY


def _data(*paragraphs, continues=()):
    """A frozen text of one passage per paragraph group."""
    return {"work": CC.work, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(paragraphs, 1)]}


@pytest.mark.parametrize("ocr, clean", [
    ("concerning that of S. Mark; t and in Greek", "concerning that of S. Mark; and in Greek"),
    ("the third Council of Carthage J (at which", "the third Council of Carthage (at which"),
    ("as says the Scripture: ''' whence the Jews", "as says the Scripture: whence the Jews"),
    ("the imitation of the Apostles?‡ Now for this", "the imitation of the Apostles? Now for this"),
    ("by the word of Christ.X My best chance", "by the word of Christ. My best chance"),
    ("I appeal to yourselves.J", "I appeal to yourselves."),
    ("the sixth general Council f), the book", "the sixth general Council), the book"),
    ("from the eternal confusion. J", "from the eternal confusion."),
    ("the great Vincent of LerinsJ also call", "the great Vincent of Lerins also call"),
    ("in his Institutions (c. 5, § 10), where", "in his Institutions (c. 5, § 10), where"),
    ("the insolence of Zwingle† and other", "the insolence of Zwingle and other"),
])
def test_note_calls_come_off(ocr, clean):
    assert D.strip_note_calls(ocr) == clean


def test_words_alone_stay():
    text = "I say, and I will say it again: a Hebrew letter, as S. Jerome says."
    assert D.strip_note_calls(text) == text


def test_parts_articles_and_chapters_make_the_sections():
    data = _data(
        ["AUTHOR'S GENERAL INTRODUCTION.*", "Gentlemen, having prosecuted the preaching."],
        ["PART I.", "Mission.", "CHAPTER I.", "THE LACK OF MISSION LEAVES THEM WITHOUT EXCUSE.",
         "First, the lack of mission."],
        ["PART II.", "The Rule of Faith.", "INTRODUCTION.", "If the advice of S. John."],
        ["ARTICLE I.", "HOLY SCRIPTURE: FIRST RULE OF FAITH.",
         "THAT THE REFORMERS HAVE VIOLATED HOLY SCRIPTURE.", "CHAPTER I.",
         "THE SCRIPTURE IS A TRUE RULE OF CHRISTIAN FAITH.", "I well know that the Scrip-"],
        ["ture is a rule.", "CHAPTER II.", "THAT THE CHURCH IS APOSTOLIC: FOURTH MARK.",
         "[This title is at the top of a blank sheet. Tr.]"],
        ["ARTICLE II.", "PURGATORY.", "INTRODUCTION.", "The Catholic Church has been accused."],
        continues={5})
    sections = D.sections(CC, data)
    assert [(s.key, s.label) for s in sections] == [
        ("introduction", "Author's General Introduction"),
        ("part-1/chapter-1", "Part I, Chapter I: The Lack of Mission Leaves Them Without Excuse"),
        ("part-2/introduction", "Part II: The Rule of Faith, Introduction"),
        ("part-2/article-1/chapter-1", "Part II, Article I, Chapter I: The Scripture Is a True "
                                       "Rule of Christian Faith"),
        # Chapter II's sheet is blank, its translator's line left out: no section.
        ("part-2/article-2/introduction", "Part II, Article II: Purgatory, Introduction")]
    chapter = sections[3]
    # The Article's two title lines are headings; a word broken across passages is joined.
    assert chapter.heads["THAT THE REFORMERS HAVE VIOLATED HOLY SCRIPTURE."] == 2
    assert chapter.paragraphs[-1] == "I well know that the Scripture is a rule."
    # A chapter under a Part alone is level 2, under an Article level 3.
    assert sections[1].heads["CHAPTER I."] == 2 and chapter.heads["CHAPTER I."] == 3


def test_a_passage_that_runs_on_shows_the_paragraph_it_finishes():
    data = _data(["AUTHOR'S GENERAL INTRODUCTION.", "The living voice has a cer-"],
                 ["tain secret strength."], continues={2})
    assert D.reader_view(data, "0002") == [("The living voice has a certain secret strength.",
                                            "text")]


def test_the_check_page_shows_what_the_build_leaves_out():
    data = _data(["AUTHOR'S GENERAL INTRODUCTION.", "Gentlemen."],
                 ["[A note of the translator. Tr.]", "And so on."])
    assert D.reader_view(data, "0002") == [("[A note of the translator. Tr.]", "dropped"),
                                           ("And so on.", "text")]
    assert D.reader_view(data, "0001")[0] == ("AUTHOR'S GENERAL INTRODUCTION.", "heading")


@pytest.mark.skipif(not (TEXTS_DIR / f"{CC.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_catholic_controversy_builds_from_its_checked_text():
    doc = D.build_document(CC)
    assert doc.author == "Francis de Sales" and doc.date_display == "1595 to 1596"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Author's General Introduction"
    assert labels[1].startswith("Part I, Chapter I: The Lack of Mission")
    assert "Part III: Church Doctrines and Institutions, Introduction" in labels
    assert labels[-1].startswith("Part III, Article II, Chapter X:")
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "'''", "*", "†", "‡")), p.anchor


def test_a_letter_is_a_section_without_the_translators_apparatus():
    LT = D.LETTERS
    data = {"work": LT.work, "metadata": {"scan_id": "scan"}, "passages": [
        {"id": "0001", "pages": ["1"], "text": "\n\n".join([
            "BOOK I.", "Letters Previous to the Founding of the Visitation.",
            "[The Order was founded at Annecy. Tr.]",
            "LETTER I.", "TO THE FILLES-DIEU AT PARIS.",
            "[These were Benedictine nuns", "of the order of Fontevrault.]",
            "Exhortation and instruction on reforming their practice of poverty.",
            "From Sales, 22d November 1602.",
            "MY VERY REVEREND LADIES AND DEAR SISTERS — I have conceived so great a confidence.",
            "LETTER II.", "FROM MOTHER DE CHANTAL TO THE SAINT.", "Answer to the preceding.",
            "MY ONLY FATHER — Her own words.",
            "LETTER III.", "TO MADAME ROSE BOURGEOIS, ABBESS OF PUITS D'ORBE.", "Same Subject.",
            "ANNECY, 9th August 1619.", "YES, my daughter, I say it.",
            "VIII.", "ON THE VOCATION TO A RELIGIOUS LIFE.", "A good vocation is a firm will.",
            "LETTER X.", "Sacred challenge to my dear daughters. Francis, Bishop of Geneva.",
            "The life of man upon earth is a continual war."])}]}
    dropped = []
    sections = D.sections(LT, data, dropped=dropped)
    assert [(s.key, s.label) for s in sections] == [
        ("book-1/letter-1", "Book I, Letter I: To the Filles-Dieu at Paris"),
        ("book-1/letter-3", "Book I, Letter III: To Madame Rose Bourgeois, Abbess of Puits d'Orbe"),
        ("book-1/letter-8", "Book I, VIII: On the Vocation to a Religious Life"),
        ("book-1/letter-10", "Book I, Letter X: Sacred challenge to my dear daughters")]
    first, third, eighth, tenth = sections
    # A letter with no address opens on the Saint's own superscription, which stays.
    assert tenth.paragraphs[1:] == ["Sacred challenge to my dear daughters. Francis, Bishop of Geneva.",
                                    "The life of man upon earth is a continual war."]
    # The Book's and the letter's headings, the date line and the Saint's text stay.
    assert first.paragraphs[:4] == ["BOOK I.", "Letters Previous to the Founding of the Visitation.",
                                    "LETTER I.", "TO THE FILLES-DIEU AT PARIS."]
    assert first.paragraphs[4:] == [
        "From Sales, 22d November 1602.",
        "MY VERY REVEREND LADIES AND DEAR SISTERS — I have conceived so great a confidence."]
    # A date line's place and an opening word set in small capitals are written plainly.
    assert third.paragraphs[2:] == ["Annecy, 9th August 1619.", "Yes, my daughter, I say it."]
    # An instruction headed by its subject has no summary to leave out.
    assert eighth.paragraphs[2:] == ["A good vocation is a firm will."]
    # Left out: the Book's introduction, the notes, the summaries, and the letter to the Saint.
    left = [p.text for p in dropped]
    assert "[The Order was founded at Annecy. Tr.]" in left and "of the order of Fontevrault.]" in left
    assert "Same Subject." in left and "MY ONLY FATHER — Her own words." in left


@pytest.mark.skipif(not (TEXTS_DIR / f"{D.LETTERS.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_letters_build_from_their_checked_text():
    doc = D.build_document(D.LETTERS)
    assert doc.date_display == "1602 to 1622" and len({p.chapter_key for p in doc.passages}) == 178
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Book I, Letter I: To the Filles-Dieu at Paris"
    assert labels[-1] == "Book VI, Letter XXVIII: To a Bernardine Sister, His Cousin"
    assert not any("FROM MOTHER" in p.content for p in doc.passages)
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "'''", "*", "†", "‡")), p.anchor
