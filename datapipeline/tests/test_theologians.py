"""5.6b's theologians and spiritual writers (issue #207), from CCEL ThML: Teresa of Avila,
Francis de Sales, Julian of Norwich, Thérèse of Lisieux and Ignatius of Loyola; and from
Project Gutenberg text, Alphonsus Liguori, Brother Lawrence and John Henry Newman; the
Cloud of Unknowing, Walter Hilton, Pascal's Pensées and Chesterton's Everlasting Man
from CCEL ThML; Aquinas's Catena Aurea on Matthew and Mark, each quotation attributed
to the Father quoted; and from Project Gutenberg text, Caussade, Francis de Sales's
Maxims and Chesterton's St. Francis and Conversion, and Catherine of Siena's Letters in
Vida Scudder's selection; and Bernard's Letters from CCEL ThML."""
import os, sys
os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
os.environ.setdefault("OPENAI_API_KEY", "sk-test")
os.environ.setdefault("QDRANT_URL", "http://localhost")
os.environ.setdefault("QDRANT_API_KEY", "x")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import re

import pytest

import build_cache
import headings
from ingest import theologians as T

pytestmark = pytest.mark.skipif(
    not all(os.path.exists(os.path.join(T._SRC, w.file)) for w in T.WORKS),
    reason="5.6b's sources not in sources/theologians/ (moved from _incoming/ at merge)")

_docs = None


def _built():
    global _docs
    if _docs is None:
        _docs = {d.title: d for d in build_cache.cached(T.build_documents)}
    return _docs


def _castle():
    return _built()["The Interior Castle"]


def _life():
    return _built()["The Life of St. Teresa of Jesus"]


def _text(doc) -> str:
    return "\n".join(p.content for p in doc.passages)


def _labels(doc) -> list[str]:
    out = []
    for p in doc.passages:
        if p.chapter_label not in out:
            out.append(p.chapter_label)
    return out


def test_the_documents_under_the_collection_key():
    docs = _built()
    assert sorted(docs) == ["A Little Book of Eternal Wisdom",
                            "Abandonment, or Absolute Surrender to Divine Providence",
                            "An Essay in Aid of a Grammar of Assent",
                            "An Essay on the Development of Christian Doctrine",
                            "Apologia pro Vita Sua",
                            "Catena Aurea: Gospel of Mark",
                            "Catena Aurea: Gospel of Matthew",
                            "Europe and the Faith",
                            "Fundamental Philosophy, Volume I",
                            "Fundamental Philosophy, Volume II",
                            "Introduction to the Devout Life",
                            "Lectures on the History of the Turks in Their Relation to Europe",
                            "Letters of Catherine Benincasa",
                            "Life and Doctrine of Saint Catherine of Genoa",
                            "Lourdes",
                            "Maxims and Counsels of St. Francis de Sales",
                            "Moral Philosophy: Ethics, Deontology and Natural Law",
                            "New Poems",
                            "Paradoxes of Catholicism",
                            "Pensées",
                            "Poems",
                            "Poems of Gerard Manley Hopkins",
                            "Principle in Art",
                            "Protestantism and Catholicity Compared in Their Effects on the "
                            "Civilization of Europe",
                            "Revelations of Divine Love",
                            "Selected Poems of Francis Thompson",
                            "Sister Songs: An Offering to Two Sisters",
                            "Some Letters of Saint Bernard",
                            "St. Francis of Assisi",
                            "Ten Reasons",
                            "The Abiding Presence of the Holy Ghost in the Soul",
                            "The Adornment of the Spiritual Marriage, The Sparkling Stone, "
                            "The Book of Supreme Truth",
                            "The Autobiography of St. Ignatius",
                            "The Catholic Church and Conversion",
                            "The Catholic Church and History",
                            "The Cell of Self-Knowledge",
                            "The Cloud of Unknowing",
                            "The Devotions of Saint Anselm",
                            "The Dream of Gerontius",
                            "The Everlasting Man",
                            "The Faith of Our Fathers",
                            "The Fire of Love and The Mending of Life",
                            "The Flowing Light of the Godhead (selections)",
                            "The Glories of Mary",
                            "The Grounds of Faith",
                            "The Idea of a University",
                            "The Inner Way",
                            "The Interior Castle",
                            "The Life of Blessed Henry Suso by Himself",
                            "The Life of St. Teresa of Jesus",
                            "The Practice of the Presence of God",
                            "The Scale (or Ladder) of Perfection",
                            "The Spiritual Exercises of St. Ignatius of Loyola",
                            "The Story of a Soul",
                            "The Unknown Eros",
                            "Treatise Written to a Devout Man",
                            "Treatise on the Love of God"]
    for d in docs.values():
        assert d.collection == T.COLLECTION
        assert d.author in ("Teresa of Avila", "Francis de Sales", "Julian of Norwich",
                            "Thérèse of Lisieux", "Ignatius of Loyola",
                            "Alphonsus Liguori", "Brother Lawrence", "John Henry Newman",
                            "Anonymous", "Walter Hilton", "Blaise Pascal", "G. K. Chesterton",
                            "Thomas Aquinas (compiler)", "Jean-Pierre de Caussade",
                            "Catherine of Siena", "Bernard of Clairvaux", "Anselm",
                            "Henry Suso", "Catherine of Genoa",
                            "John Tauler", "John of Ruusbroec",
                            "Richard Rolle", "Mechthild of Magdeburg", "Robert Hugh Benson",
                            "Henry Edward Manning", "James Gibbons",
                            "Joseph Rickaby", "Hilaire Belloc", "Edmund Campion", "Bede Jarrett",
                            "Jaime Balmes", "Gerard Manley Hopkins",
                            "Francis Thompson", "Coventry Patmore")
        # The source key is the file's path under sources/.
        assert "../" + d.metadata["source_key"] == d.metadata["source_file"]
    assert (_castle().year, _life().year) == (1577, 1565)
    assert _castle().translation == "Benedictines of Stanbrook (1921)"
    assert _life().translation == "David Lewis (1904)"


def test_castle_chapters_are_the_mansions_with_teresas_preface_and_epilogue():
    labels = _labels(_castle())
    assert labels[0] == "Preface" and labels[-1] == "Epilogue"
    assert labels[1] == "The First Mansions · Chapter I. Description of the Castle"
    assert "The Sixth Mansions · Chapter XI. The Dart of Love" in labels
    assert len(labels) == 2 + 27          # 2, 1, 2, 3, 4, 11 and 4 chapters
    # Zimmerman's introductory note to VI, ch. iii is not a chapter.
    assert not any("Introductory" in label for label in labels)


def _opening_marks(doc, key):
    p = next(p for p in doc.passages if p.chapter_key == key)
    return [(p.content[m["at"]:m["end"]], m["level"])
            for m in (p.metadata or {}).get("headings", [])]


def test_castle_leaves_out_the_editors_and_keeps_teresas_headings_in_the_text_marked():
    """Teresa's headings stay in the text, marked (Carter, 23 Nov 2026)."""
    text = _text(_castle())
    assert "No trace of these trials is to be found" not in text     # introduction
    assert "new edition the wording has been revised" not in text    # Zimmerman's note
    assert "Plan of this book" not in text                           # chapter outline
    assert _opening_marks(_castle(), "iv")[0][0].startswith(
        "THIS TREATISE, STYLED THE INTERIOR CASTLE, WAS WRITTEN BY TERESA OF JESUS")
    marks = _opening_marks(_castle(), "v.i")
    assert marks[0] == ("THE FIRST MANSIONS", 1)                   # the mansion's own heading
    assert marks[1][0].startswith("THIS CHAPTER TREATS OF THE BEAUTY AND DIGNITY OF OUR SOULS")
    assert marks[1][1] == 2
    first = next(p for p in _castle().passages if p.chapter_key == "v.i")
    assert "\n\n1. While I was begging our Lord to-day" in first.content
    assert first.metadata["book"] == "The First Mansions"
    assert not any("heading" in (p.metadata or {}) for p in _castle().passages)


def test_every_castle_chapter_keeps_teresas_heading():
    chapters = {p.chapter_key for p in _castle().passages if p.metadata.get("book")}
    heads = {k: [t for t, level in _opening_marks(_castle(), k) if level == 2]
             for k in chapters}
    assert len(heads) == 27 and all(len(h) == 1 for h in heads.values())
    # An empty paragraph stands before the heading in IV ch. ii and VI ch. iv.
    assert heads["viii.ii"][0].startswith("CONTINUES THE SAME SUBJECT")
    assert heads["x.v"][0].startswith("TREATS OF HOW GOD SUSPENDS THE SOUL IN PRAYER")
    mansions = [t for k in chapters for t, level in _opening_marks(_castle(), k) if level == 1]
    assert len(mansions) == 7


def test_an_opening_i_keeps_the_next_word_in_normal_case():
    assert "1. I have known some" in _text(_castle())


def test_castle_reads_note_255s_caller_out():
    text = _text(_castle())
    assert "described later on. It takes place far" in text
    assert " 8 It takes" not in text


def test_life_has_its_prologue_forty_chapters_and_the_relations():
    labels = _labels(_life())
    assert labels[0] == "Prologue"
    chapters = [label for label in labels if label.startswith("Chapter ")]
    assert len(chapters) == 40
    assert chapters[0] == "Chapter I. Childhood and Early Impressions"
    # "St." does not end the argument's first sentence.
    assert "Chapter XXX. St. Peter of Alcantara Comforts the Saint" in chapters
    relations = [label for label in labels if label.startswith("The Relations · ")]
    assert relations == [f"The Relations · Relation {n}" for n in (
        "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI")]


def test_life_opens_each_chapter_with_teresas_own_heading():
    (heading,) = _opening_marks(_life(), "viii.ii")
    assert heading[1] == 2 and heading[0].startswith(
        "In which she tells how God began to dispose this soul from childhood for virtue")
    first = next(p for p in _life().passages if p.chapter_key == "viii.ii")
    assert first.content.startswith(heading[0] + "\n\n1. I had a father and mother")
    with_heading = {p.chapter_key for p in _life().passages
                    if any(m["level"] == 2 for m in (p.metadata or {}).get("headings", []))}
    assert len(with_heading) == 40
    assert _opening_marks(_life(), "ix.i") == [("The Relations.", 1)]
    # The headings are not Lewis's (Zimmerman's introduction); the document says so.
    assert "left out of the original translation" in _life().notes


def test_castle_epilogue_ends_with_teresas_amen():
    epilogue = [p for p in _castle().passages if p.chapter_key == "xii"]
    assert epilogue[-1].content.rstrip().endswith("Amen.")
    assert "HERE ENDS THE INTERIOR CASTLE" not in _text(_castle())


def test_life_leaves_out_the_editors_matter():
    text = _text(_life())
    assert "This translation of the Life of St. Teresa is so excellent" not in text
    assert "great-grandmother on the father's side was Teresa Sanchez" not in text
    assert "Childhood and Early Impressions. The Blessing" not in text   # Lewis's argument
    assert "Relations or Manifestations" not in text                    # their title page
    assert "This date refers to the first account" not in text          # Báñez's note
    assert "Fray Do Bañes" not in text
    assert "{p. 479}" not in text                                       # page marker
    assert text.count("This book was finished in June, 1562.") == 1
    # A bracketed note call leaves with its note (ch. xxvi).
    assert "I had never had a vision. But, a very few days afterwards" in text


def test_no_heading_or_note_leaks_and_passages_are_not_empty():
    for doc in _built().values():
        anchors = [p.anchor for p in doc.passages]
        assert len(anchors) == len(set(anchors)), doc.title
        for p in doc.passages:
            assert p.content.strip() and p.chapter_label and p.chapter_key
            # A chapter line opens a passage only as a marked heading.
            marked = any(m["at"] == 0 for m in p.metadata.get("headings") or [])
            assert marked or not p.content.startswith(("CHAPTER", "Chapter ")), p.anchor


def test_a_paragraph_split_at_a_page_break_is_one_paragraph():
    text = _text(_life())
    assert "most grievously tormented; and then it was that these two assaults" in text
    # Across the page marker the build drops (Relation XI).
    assert "for so many years when I thought I was under a delusion" in text
    for doc in (_castle(), _life()):
        for p in doc.passages:
            assert not re.search(r"(?:[a-z,]|\bI)\n\n(?!\d+\. )|\n\n[a-z]", p.content), p.anchor
    # The Devout Life's (Body paragraphs join too).
    assert "as much devotion as I ought; I have not loved my neighbour" in _text(_devout())
    # A numbered paragraph after "Amen" stays its own (VI ch. i).
    assert "for ever blessed! Amen\n\n25. The devils" in _text(_castle())


def test_genres_by_source_key():
    assert T.genre("theologians/desales-devout_life.xml") == "manual"
    assert T.genre("theologians/desales-love.xml") == "treatise"
    assert T.genre("theologians/teresa-castle2.xml") == "treatise"
    assert T.genre("theologians/teresa-life.xml") == "other"
    assert T.genre("medieval/on-loving-god.xml") is None


def test_the_extractor_reads_the_headings_as_the_adapter_does():
    classes, divs, paragraphs = T.not_body("../theologians/teresa-castle2.xml")
    assert classes == {"Outline": "apparatus"}
    assert not divs and paragraphs == {"xii-p3": "apparatus"}       # the colophon
    assert T.not_body("../theologians/teresa-life.xml") == (
        {}, frozenset({"v"}), {"viii.xli-p58": "apparatus", "ix.xi-p12": "apparatus"})
    assert T.not_body("../theologians/desales-love.xml")[1] == frozenset(
        {"ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii"})
    assert T.not_body("teresa-life.xml") == ({}, frozenset(), {})


def test_source_lock_reads_the_theologians_folder():
    from scripts import source_lock as SL

    inputs = SL._ADAPTER_DIRS["theologians"]()
    assert inputs == {**{f"theologians/{w.file}": w.url for w in T.WORKS},
                      **{f"theologians/{p}": u for p, u in T.HOPKINS_1918_PAGES.items()}}
    assert SL._role_and_url(SL.SOURCES, "theologians", "theologians/teresa-life.xml",
                            None, {}) == ("adapter-input", "https://ccel.org/ccel/t/teresa/life.xml")
    assert SL._role_and_url(SL.SOURCES, "theologians", "theologians/other.xml", None, {}) \
        == ("vendored-unregistered", None)


# --------------------------------------------------------------------------- de Sales

def _devout():
    return _built()["Introduction to the Devout Life"]


def _love():
    return _built()["Treatise on the Love of God"]


def _marks(p):
    return [(p.content[m["at"]:m["end"]], m["level"], m.get("chapter_title", False))
            for m in (p.metadata or {}).get("headings", [])]


def test_devout_life_is_the_preface_and_five_parts():
    labels = _labels(_devout())
    assert labels[0] == "Preface"
    assert labels[1] == "Part I · Chapter I. What true Devotion is"
    assert labels[-1] == "Part V · Chapter XVIII. Three Important and Final Counsels"
    assert len(labels) == 1 + 24 + 21 + 41 + 15 + 18
    assert (_devout().year, _devout().translation) == (
        1609, "Anonymous translation (Rivingtons, 1876)")
    text = _text(_devout())
    assert "Library of Spiritual Works" not in text and ". . ." not in text   # title, contents
    assert "Pausias of Sicyon" not in text                                    # a note
    assert text.startswith("Dear reader, I request you")                      # opening caps


def test_devout_life_marks_its_meditations_headings():
    first = next(p for p in _devout().passages if p.chapter_key == "iii.ix")
    assert _marks(first)[:3] == [("Of Creation.", 2, False), ("Preparation.", 3, False),
                                 ("Considerations.", 3, False)]
    ninth = next(p for p in _devout().passages if p.chapter_key == "iii.xvii")
    assert _marks(ninth)[0][0] == "On the Choice open to you between Heaven and Hell."
    marked = [m for p in _devout().passages for m in _marks(p)]
    assert sum(1 for m in marked if m[1] == 2) == 10          # one subject per meditation
    assert sum(1 for m in marked if m[1] == 3) == 36
    assert {p.chapter_key for p in _devout().passages
            if any(m[1] > 1 for m in _marks(p))} == {
        f"iii.{n}" for n in ("ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii",
                             "xviii")}


def test_love_of_god_is_the_prayer_preface_and_twelve_books():
    labels = _labels(_love())
    assert labels[:3] == ["Dedicatory Prayer", "Preface", "Book I · Chapter I. That for "
                          "the Beauty of Human Nature God Has Given the Government of All "
                          "the Faculties of the Soul to the Will"]
    assert len(labels) == 2 + 188
    assert all(len(label.split(" · ")[-1]) <= 140 for label in labels)    # cut as thml_doc
    # The label is the printed title, not CCEL's typed div title ("Died by and").
    assert "Book VII · Chapter XIV. That the Glorious Virgin Died by an Extremely Sweet " \
           "and Tranquil Death" in labels
    # Chapters whose div titles carry no number take it from their "CHAPTER N." line.
    assert "Book VII · Chapter VI. Of the Signs of Good Rapture, and of the Third Species " \
           "of the Same" in labels
    text = _text(_love())
    assert "following treatise presents, at first sight" not in text   # Mackey's introduction
    assert "TAN BOOKS" not in text and "Bookdealer" not in text        # TAN's pages
    assert "THE END." not in text


def test_love_of_god_keeps_each_chapter_title_in_the_text_marked():
    openers = {}
    for p in _love().passages:
        openers.setdefault(p.chapter_key, p)
    titled = [p for p in openers.values() if _marks(p)]
    assert len(titled) == 188
    cut = 0
    for p in titled:
        title, level, repeats = _marks(p)[-1]      # a book's first also opens with the book's
        assert level == 1 and title in p.content
        # It repeats the label only where the label holds it whole; a cut label leaves it
        # for the reader to show.
        whole = p.chapter_label.split(" · ", 1)[1].split(". ", 1)[1]
        assert repeats == (headings.normalized(title) == headings.normalized(whole))
        cut += not repeats
    assert cut == 9
    # A long first paragraph does not leave the title alone in a piece (V ch. vii).
    vii = openers["vi.vii"]
    assert vii.content.startswith("HOW THE DESIRE TO EXALT AND MAGNIFY GOD") \
        and "The love of benevolence, then," in vii.content


def test_each_book_and_part_opens_with_its_own_heading():
    def opening(doc, key):
        return _marks(next(p for p in doc.passages if p.chapter_key == key))[0]

    assert opening(_love(), "ii.i") == (
        "BOOK I. CONTAINING A PREPARATION FOR THE WHOLE TREATISE.", 1, False)
    assert opening(_love(), "iii.i")[0] == \
        "THE SECOND BOOK. THE HISTORY OF THE GENERATION AND HEAVENLY BIRTH OF DIVINE LOVE."
    assert opening(_devout(), "v.i") == (
        "PART III. CONTAINING COUNSELS CONCERNING THE PRACTICE OF VIRTUE.", 1, False)
    books = [m for p in _love().passages for m in _marks(p) if "BOOK" in m[0]]
    parts = [m for p in _devout().passages for m in _marks(p) if m[0].startswith("PART ")]
    assert (len(books), len(parts)) == (12, 5)


def test_love_of_god_reads_its_verse_line_by_line():
    p = next(p for p in _love().passages if "Mercy, O Lord, hath not thy soul" in p.content)
    assert "Mercy, O Lord, hath not thy soul forsaken,\nE’en while thy justice" in p.content
    assert "If thou hast ill done, chide thyself bitterly,\nIf thou hast well done" \
        in _text(_love())
    assert "Saint Francis’ song, —\n\n“So vast the joys that I await,\nNo earthly travail" \
        in _text(_devout())


def test_de_sales_stray_note_callers_are_read_out():
    assert "and I am His. A bundle of myrrh" in _text(_devout())
    assert "as his own soul. The great Apostle" in _text(_love())
    assert "excessive watching, fasting, or overwork" in _text(_devout())
    # A numbered step glued to the sentence before it (meditations VII to X).
    assert "in God’s Presence. 2. Humble yourself" in _text(_devout())
    assert not re.search(r"[a-z][.!?”]\d{1,2}\. [A-Z]", _text(_devout()))


def test_the_works_are_opted_into_the_heading_checks():
    import health

    documents = health.load_patterns()["H7_unmarked_heading"]["documents"]
    # The Pensées print no headings (the sections and their titles are Brunschvicg's,
    # labels only), so there is nothing to check; their short fragments would read as
    # headings.
    marking = {d.id for d in _built().values() if d.title != "Pensées"}
    assert marking <= set(documents) and _pensees().id not in documents


# --------------------------------------------------------------------------- Julian, Thérèse

def _julian():
    return _built()["Revelations of Divine Love"]


def _therese():
    return _built()["The Story of a Soul"]


def test_julian_is_the_86_chapters_under_their_revelations():
    labels = _labels(_julian())
    assert labels[:4] == ["Chapter I", "Chapter II", "Chapter III",
                          "The First Revelation · Chapter IV"]
    numbers = [label.rsplit("Chapter ", 1)[1] for label in labels]
    assert len(numbers) == len(set(numbers)) == 86
    # The file types LXXXII as "LXXII"; its place says which it is.
    assert "The Sixteenth Revelation · Chapter LXXXII" in labels
    assert (_julian().year, _julian().translation) == (1393, "Grace Warrack (1901)")


def test_julian_leaves_out_the_scribe_glosses_and_warracks_chapter_subtitles():
    text = _text(_julian())
    assert "Amen Jesu amen" not in text and "Sloane MS." not in text     # the scribe's
    assert "dearworthy Passion" in text                                  # gloss gone
    assert "precious, honoured" not in text
    assert "I saw . . . as it were in the time of His Passion" not in text   # subtitle
    first = next(p for p in _julian().passages if p.chapter_key == "ii.i")
    assert first.content.startswith("In this [moment] suddenly I saw the red blood")
    assert not any((p.metadata or {}).get("headings") for p in _julian().passages)


def test_story_of_a_soul_is_hers_only():
    labels = _labels(_therese())
    assert labels[0] == "Chapter I. Earliest Memories"
    assert labels[10] == "Chapter XI. A Canticle of Love"
    assert labels[11] == "Counsels and Reminiscences"
    assert "Letters to Her Sister Céline · Letter I" in labels
    assert "Letter to Her Cousin, Jeanne Guérin (Madame La Néele)" in labels
    assert "Prayers · An Act of Oblation As a Victim of Divine Love" in labels
    text = _text(_therese())
    for editors in ("electronic edition", "Cardinal Bourne", "END OF THE AUTOBIOGRAPHY",
                    "Most of what follows has been gathered", "(Written during her retreat",
                    "This Prayer was found after the death", "Written for a Novice",
                    "MY SONG OF TO-DAY", "Oh! how I love Thee, Jesus!", "* * *", ". . . . . ."):
        assert editors not in text, editors
    assert "It is to you, dear Mother, that I am about to confide the story of" in text
    assert "J.M.J.T.\n\nMay 8, 1888.\n\nDearest Céline,—There are moments" in text
    assert "Thérèse." in text and "ThÉRÈSE" not in text            # accented opening caps
    assert "novices recorded" in _therese().notes


def test_julian_and_therese_genres():
    assert T.genre("theologians/julian-revelations.xml") == "treatise"
    assert T.genre("theologians/therese-autobio.xml") == "other"


def test_therese_letters_keep_their_dates_and_prayers_their_epigraphs():
    labels = _labels(_therese())
    assert "Letters to Sister Mary of the Sacred Heart · Letter I, February 21, 1888" in labels
    text = _text(_therese())
    assert re.search(r"(?m)^1889\.$", text)                    # a year-only dateline kept
    # Letter V is of 1889 (the file prints 1899); the omission mark after it stays apart.
    assert "March 12, 1889.\n\n… I must forget this world" in text
    various = next(p for p in _therese().passages if p.chapter_key == "xxix.iv")
    roles = [(various.content[m["at"]:m["end"]][:20], m["role"])
             for m in various.metadata["headings"]]
    assert roles == [('"If you ask the Fath', "epigraph"), ('"Just as the King\'s ', "epigraph")]
    joan = next(p for p in _therese().passages if p.chapter_key == "xxix.vii")
    assert joan.content.startswith("PRAYER\n\nInspired by the sight of a statue")
    assert [m["level"] for m in joan.metadata["headings"]] == [1, 2]
    # Each prayer opens with its own printed title, marked as repeating its label.
    humility = next(p for p in _therese().passages if p.chapter_key == "xxix.viii")
    assert humility.content.startswith("PRAYER TO OBTAIN HUMILITY\n\nO JESUS!")
    assert humility.metadata["headings"][0] == {"at": 0, "end": 25, "level": 1,
                                                "role": "heading", "chapter_title": True}


def test_lines_split_without_a_page_break_stay_apart_unless_the_second_runs_on():
    # In Julian and Thérèse, a lead-in ending in a dash and an address are separate
    # paragraphs; de Sales's files join as #460 built them.
    assert "Annecy, the day of the most loving Apostles S. Peter and S. Paul. 1616." \
        in _text(_love())
    assert "open example.—\n\nIt is the most worship" in _text(_julian())
    assert "Your little daughter,\n\nTeresa of the Child Jesus." in _text(_therese())
    # A sentence cut with nothing between, its second part in lower case, is one.
    assert "as much devotion as I ought; I have not loved my neighbour" in _text(_devout())
    assert "Our way and our heaven is true love" in _text(_julian())


# --------------------------------------------------------------------------- Ignatius

def _exercises():
    return _built()["The Spiritual Exercises of St. Ignatius of Loyola"]


def _autobiography():
    return _built()["The Autobiography of St. Ignatius"]


def _passage(doc, anchor):
    return next(p for p in doc.passages if p.anchor == anchor)


def _heads(p):
    return [(p.content[m["at"]:m["end"]], m.get("level"), bool(m.get("chapter_title")))
            for m in p.metadata.get("headings") or []]


def test_exercises_are_the_annotations_weeks_methods_mysteries_and_rules():
    labels = _labels(_exercises())
    assert labels[:3] == ["Annotations", "Presupposition", "First Week · Principle and Foundation"]
    assert "Second Week · The Fourth Day. Two Standards" in labels
    assert "Three Methods of Prayer · First Method. I. The Ten Commandments" in labels
    assert labels[-1] == "Rules · To Have the True Sentiment"
    assert "The Mysteries of the Life of Christ Our Lord · Of the Supper at Bethany" in labels
    assert ("The Mysteries of the Life of Christ Our Lord · Of the Eighth and Ninth "
            "Apparitions") in labels
    text = _text(_exercises())
    # Mullan's preface and general note, the approbations, Paul III's brief and Father
    # Diertins's prayer are the edition's, not Ignatius's.
    for gone in ("present translation of the Exercises", "No change whatever is made",
                 "Diertins", "ROUSE up", "Francis de Borgia", "Given at St. Mark"):
        assert gone not in text
    assert sum(p.metadata.get("editor_note_count", 0) for p in _exercises().passages) == 41
    assert (_exercises().year, _exercises().translation) == (1548, "Elder Mullan (1914)")


def test_exercises_keep_the_manuscripts_headlines_in_the_text_marked():
    # A section's heading over its first chapter; a chapter's title, then its subtitle.
    assert _heads(_passage(_exercises(), "xii.i"))[:2] == [
        ("FIRST WEEK", 1, False), ("PRINCIPLE AND FOUNDATION", 1, True)]
    assert _heads(_passage(_exercises(), "xii.v")) == [
        ("FIRST EXERCISE", 1, True),
        ("IT IS A MEDITATION WITH THE THREE POWERS ON THE FIRST, THE SECOND AND THE THIRD "
         "SIN", 2, False)]
    # A title repeats its label though the label lower-cases "at".
    assert _heads(_passage(_exercises(), "xviii.xxv"))[0] == (
        "OF THE SUPPER AT BETHANY", 1, True)
    # One printed heading set over several lines is one heading.
    assert _heads(_passage(_exercises(), "xiii.ii"))[0][0] == (
        "THE FIRST DAY AND FIRST CONTEMPLATION IT IS ON THE INCARNATION AND CONTAINS THE "
        "PREPARATORY PRAYER, THREE PRELUDES, THREE POINTS AND ONE COLLOQUY")
    # A heading inside a chapter is level 2, in its place.
    third = _passage(_exercises(), "xiii.iii")
    assert ("THE THIRD CONTEMPLATION WILL BE A REPETITION OF THE FIRST AND SECOND EXERCISE",
            2, False) in _heads(third)
    # The work's title stands over the Presupposition, after the Annotations.
    assert _passage(_exercises(), "xi").content.startswith(
        "SPIRITUAL EXERCISES to conquer oneself and regulate one’s life")


def test_exercises_read_out_page_references_and_keep_the_examen_chart():
    text = _text(_exercises())
    assert not re.search(r"\b[Pp]p?\.\s*\d", text)
    assert "the Particular Examen, and then the General Examen" in text
    assert "the Deadly Sins, etc. Let him be recommended" in text
    assert "for recognising different spirits.\n" in text and ".." not in text.replace("...", "")
    assert "Consolation and desolation are spoken of" not in text
    assert "Twelfth Day. On Palm Sunday." in text
    assert "INCLUSIVELY\n\nand it contains the Preparatory Prayer, three Preludes" in text
    assert "and so on.\n\nG\nG\nG\nG\nG\nG" in text
    assert "Ibidem." in text and "lbidem" not in text


def test_autobiography_is_da_camaras_preface_and_the_eight_chapters():
    doc = _autobiography()
    labels = _labels(doc)
    assert labels[0] == "Preface of the Writer"
    assert labels[1] == ("Chapter I. His Military Life—He Is Wounded at the Siege of "
                         "Pampeluna—His Cure—Spiritual Reading—The Apparition—The Gift of "
                         "Chastity")
    assert labels[-1] == ("Chapter VIII. His Arrival in His Native Land and the Virtues "
                          "Practised There—His Journey into Spain and Italy")
    assert len(labels) == 9 and all(len(label) <= 140 for label in labels)
    text = _text(doc)
    assert text.startswith("Jesus, Mary. In the year 1553")
    # O'Conor's preface, caption, chapter summaries and appendix are the editor's.
    for gone in ("Bollandists", "Preface of Father Louis Gonzalez", "HIS MILITARY LIFE",
                 "ST. IGNATIUS AND HIS WORK FOR EDUCATION", "kingdom of Navarre"):
        assert gone not in text
    assert text.rstrip().endswith("Master Natalis can tell the rest.")
    assert not any(p.metadata.get("headings") for p in doc.passages)
    assert doc.notes == T.IGNATIUS_NOTE and doc.year == 1555


# --------------------------------------------------------------------------- Gutenberg

def _glories():
    return _built()["The Glories of Mary"]


def _lawrence():
    return _built()["The Practice of the Presence of God"]


def test_gutenberg_reader_cuts_the_licence_and_puts_notes_at_their_callers():
    from ingest import gutenberg_text as G
    root = G.read_root(os.path.join(T._SRC, "pg72411.txt"), "FOOTNOTES")
    paras = list(root[0])
    assert sum(1 for p in paras for c in p if c.tag == "note") == 1934
    text = " ".join("".join(p.itertext()) for p in paras)
    assert "Project Gutenberg" not in text and "INDEX." not in text
    # A note running into a second paragraph stays one note.
    note = next(c for p in paras for c in p if c.tag == "note" and c.get("n") == "20")
    assert note.text.endswith("Filii gloriam cum Matre, non tam communem judico, quam "
                              "eamdem. S. Arnol. de Laud. Virg.")


def test_glories_of_mary_is_the_authors_parts_and_devotions():
    doc = _glories()
    labels = _labels(doc)
    assert labels[:5] == ["Protest of the Author", "Petition of the Author to Jesus and Mary",
                          "To the Reader", "Introduction",
                          "Prayer to the Blessed Virgin to Obtain a Good Death"]
    assert ("Part I · Chapter I, Section I. Of the Great Confidence We Should Have in "
            "Mary, Because She Is the Queen of Mercy") in labels
    assert "Part I · Chapter III, Section II. Mary, the Hope of Sinners" in labels
    assert "Part I · Chapter IX. How Great Is the Clemency and Mercy of Mary" in labels
    assert "Part II · Discourse I. On the Immaculate Conception of Mary" in labels
    assert "Part II · On the Second Dolor. Of the Flight of Jesus into Egypt" in labels
    assert "Part II · Devotion I. Of the “Hail Mary”" in labels
    assert labels[-1] == "Acclamations in Praise of Mary"
    text = _text(doc)
    for gone in ("first complete translation of the work ever made", "Archbishop of New York",
                 "PAGE.", "END OF THE FIRST PART", "SALVE REGINA, MATER MISERICORDIÆ",
                 "VITA, DULCEDO", "HAST THE HOPE"):
        assert gone not in text
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 1934
    assert doc.metadata["gutenberg_ebook"] == 72411
    assert (doc.year, doc.translation) == (1750, T.ANONYMOUS_1852)


def test_glories_of_mary_marks_its_headings():
    first = next(p for p in _glories().passages
                 if p.chapter_label.startswith("Part I · Chapter I, Section I."))
    assert [(t, lvl) for t, lvl, _ in _heads(first)][:5] == [
        ("PART FIRST: ON THE SALVE REGINA.", 1), ("CHAPTER I.", 1),
        ("Hail queen, Mother of mercy.", 2), ("SECTION I.", 1),
        ("OF THE GREAT CONFIDENCE WE SHOULD HAVE IN MARY, BECAUSE SHE IS THE QUEEN OF "
         "MERCY.", 1)]
    assert _heads(first)[4][2]                          # repeats its label
    marks = [t for p in _glories().passages for t, _, _ in _heads(p)]
    assert marks.count("EXAMPLE.") == 38 and marks.count("PRAYER.") == 38
    assert "Prayer of St. Ephrem." in marks and "MONDAY." in marks


def test_brother_lawrence_is_the_conversations_and_letters():
    doc = _lawrence()
    labels = _labels(doc)
    assert labels[0] == "Conversations · First Conversation"
    assert labels[4] == "Letters · First Letter" and labels[-1] == "Letters · Fifteenth Letter"
    assert len(labels) == 19
    text = _text(doc)
    assert "Publishers of Evangelical Literature" not in text
    assert "This book consists of notes" not in text            # Revell's preface
    assert "I suppose he means" not in text                     # a translator's note
    assert "To the Reverend--\n\nNot finding" in text
    assert not any(t.startswith("To the") for p in doc.passages for t, _, _ in _heads(p))
    # The Letters' numbers and the Eighth's caption are the editor's: labels only.
    assert "FIRST LETTER." not in text and "Concerning wandering thoughts" not in text
    assert "LETTERS." not in text
    assert "Letters · Eighth Letter. Concerning Wandering Thoughts in Prayer" in labels
    assert "FIRST CONVERSATION." in text
    assert doc.notes == T.LAWRENCE_NOTE and doc.metadata["gutenberg_ebook"] == 13871
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 4


def test_gutenberg_works_keep_their_vulgate_scripture_references_as_footnotes():
    from ingest.scripture_notes import scripture_reference
    # Read only where a work asks: every other collection's footnotes stay as they were.
    assert scripture_reference("Joan. xix. 26.") is None
    assert scripture_reference("Joan. xix. 26.", vulgate=True) == "Joan. xix. 26."
    assert scripture_reference("Gal. i, 10; Eph. vi, 5, 6.", vulgate=True) == \
        "Gal. i, 10; Eph. vi, 5, 6."
    assert scripture_reference("Serm. 18, de Sanct.", vulgate=True) is None
    # The Turks' "Isai." (5.6b), on the edition path only.
    assert scripture_reference("Isai. xli. 25: Jer. i. 14.", vulgate=True) == \
        "Isai. xli. 25: Jer. i. 14."
    assert scripture_reference("Isai. xli. 25.") is None
    glories = [f["text"] for p in _glories().passages for f in p.metadata.get("footnotes") or []]
    assert "Eccli. xxiv. 19." in glories and "Cant. 6, 9." in glories and len(glories) == 87
    # St Bridget's Revelations, cited by book and chapter, is no Apocalypse ("Psal. l." is).
    assert scripture_reference("Rev. l. 4, c. 53.", vulgate=True) is None
    assert scripture_reference("Rev. l. 1. c. 46.", vulgate=True) is None
    assert scripture_reference("Psal. l. 19.", vulgate=True) == "Psal. l. 19."
    assert not any(f.startswith("Rev.") for f in glories)
    assert [f["text"] for p in _lawrence().passages
            for f in p.metadata.get("footnotes") or []] == ["Gal. i, 10; Eph. vi, 5, 6."]


# --------------------------------------------------------------------------- Newman

def _apologia():
    return _built()["Apologia pro Vita Sua"]


def _development():
    return _built()["An Essay on the Development of Christian Doctrine"]


def _idea():
    return _built()["The Idea of a University"]


def _grammar():
    return _built()["An Essay in Aid of a Grammar of Assent"]


def _note_count(doc) -> int:
    return sum(p.metadata.get("editor_note_count", 0) for p in doc.passages)


def test_gutenberg_notes_inline_or_after_each_chapter_meet_their_callers_by_label():
    from ingest import gutenberg_text as G
    plain = [(t, False) for t in (
        "First [1] and second [2].", "[1] One.", "[2] Two.", "Then (1) a list [1] again.",
        "[1] Again one.")]
    inline = G.NoteStyle(inline=True, note=re.compile(r"^\[(\d+)\]\s*(.*)$", re.S))
    body, notes = G.split_notes(plain, inline)
    assert [t for t, _ in body] == ["First [1] and second [2].", "Then (1) a list [1] again."]
    assert notes == [("1", "One.", 1), ("2", "Two.", 1), ("1", "Again one.", 2)]
    calls = G.match_notes([t for t, _ in body], notes, inline)
    assert sorted(calls) == [(0, 6), (0, 21), (1, 16)]      # the restarted [1] is the second's
    # Blocks after each chapter, each ended by the next heading in capitals.
    blocks = [(t, False) for t in ("Text [1:1].", "FOOTNOTES:", "[1:1] A note.",
                                   "its second paragraph.", "CHAPTER II.", "More [2:1].",
                                   "FOOTNOTES:", "[2:1] Another.")]
    style = G.NoteStyle(caller=re.compile(r"\[(\d+:\d+)\]"),
                        note=re.compile(r"^\[(\d+:\d+)\]\s*(.*)$", re.S),
                        heading="FOOTNOTES:", repeated=True)
    body, notes = G.split_notes(blocks, style)
    assert [t for t, _ in body] == ["Text [1:1].", "CHAPTER II.", "More [2:1]."]
    assert notes == [("1:1", "A note. its second paragraph.", 1), ("2:1", "Another.", 3)]
    with pytest.raises(ValueError, match="has no caller"):
        G.match_notes(["No call here."], [("1", "Orphan.", 1)], style)


def test_apologia_is_the_preface_five_chapters_and_notes_a_to_g():
    doc = _apologia()
    labels = _labels(doc)
    assert labels[:2] == ["Preface",
                          "Chapter I. History of My Religious Opinions to the Year 1833"]
    assert labels[5] == "Chapter V. Position of My Mind Since 1845"
    assert labels[6] == "Notes · Note A. Liberalism"
    assert labels[-1] == "Notes · Note G. Lying and Equivocation" and len(labels) == 13
    first = next(p for p in doc.passages if p.chapter_label == labels[1])
    assert _heads(first) == [("MY RELIGIOUS OPINIONS.", 1, False), ("CHAPTER I.", 1, False),
                             ("HISTORY OF MY RELIGIOUS OPINIONS TO THE YEAR 1833.", 1, True)]
    text = _text(doc)
    # Newman's own brackets stay; no editor printed any.
    assert 'It made a great impression here [Oxford]; and' in text
    # Note D's calendar of saints, a table, and the Supplemental Matter are left out.
    assert "Elvan, B. and Medwyne" not in text and "Ninian, B. Apostle" not in text
    assert "This List, originally made in 1865" not in text
    assert "Project Gutenberg" not in text and "CONTENTS." not in text
    assert _note_count(doc) == 21
    assert [f["text"] for p in doc.passages for f in p.metadata.get("footnotes") or []] == \
        ["Matt. xxiv. 15.", "Deut. xxxiii. 12."]
    assert (doc.year, doc.translation, doc.notes) == (1864, None, T.APOLOGIA_NOTE)
    assert doc.metadata["gutenberg_ebook"] == 22088


def test_development_is_the_1878_text_with_its_dedication_and_prefaces():
    doc = _development()
    labels = _labels(doc)
    assert labels[:5] == ["Dedication", "Preface to the Edition of 1878",
                          "Advertisement to the First Edition", "Postscript",
                          "Part I · Introduction"]
    assert "Part II · Chapter V, Section II. Second Note. Continuity of Principles" in labels
    assert labels[-1] == ("Part II · Chapter XII. Application of the Seventh Note of a True "
                          "Development") and len(labels) == 36
    text = _text(doc)
    for gone in ("OCULI MEI DEFECERUNT", "NUNC DIMITTIS", "THE END.", "TRANSCRIBER",
                 "+stêrigma+"):
        assert gone not in text
    assert "(stêrigma)" in text                       # Greek between plus signs, read out
    assert "[315:3]" not in text                      # a note the edition calls twice
    assert "Part II · Chapter VIII. Application of the Third Note of a True Development" \
        in labels
    marks = [(t, lvl) for p in doc.passages for t, lvl, _ in _heads(p)]
    assert ("§ 1. The Arians of the Gothic Race.", 2) in marks
    assert ("(1.) Canon of the New Testament.", 2) in marks
    assert sum(t.startswith(("§", "(")) for t, _ in marks) == 26
    assert _note_count(doc) == 400
    assert (doc.year, doc.notes) == (1878, T.DEVELOPMENT_NOTE)


def test_idea_is_the_discourses_and_the_lectures():
    doc = _idea()
    labels = _labels(doc)
    assert labels[:2] == ["Preface", "University Teaching · Discourse I. Introductory"]
    assert ("University Subjects · Lecture I. Christianity and Letters. A Lecture in the "
            "School of Philosophy and Letters") in labels
    assert labels[-1] == "University Subjects · Note on Page 478" and len(labels) == 23
    first = next(p for p in doc.passages if p.chapter_label == labels[1])
    assert _heads(first)[:4] == [("UNIVERSITY TEACHING.", 1, False), ("Discourse I.", 1, False),
                                 ("Introductory.", 1, True), ("1.", 2, False)]
    text = _text(doc)
    assert "MY DEAR MONSELL," in text and "INDEX." not in text
    marks = [t for p in doc.passages for t, _, _ in _heads(p)]
    # A lecture's sections and their captions are marked; Lecture IV's stage directions
    # and its letters' quoted salutations are text.
    assert marks.count("§ 1.") == 3 and "In its relation to Religious Literature." in marks
    assert "Composition." in marks and "Its Policy." in marks
    assert "Mr. White’s view of Latin translation." in marks
    assert "“FORTES FORTUNA ADJUVAT.”" in marks          # Mr. Brown's exercise
    for line in ("A silence.", "A silence on both sides.", "“MY DEAR SIR,", "“ROBERT.”"):
        assert line not in marks and line in text
    assert _note_count(doc) == 51 and doc.notes == T.IDEA_NOTE


def test_grammar_is_its_two_parts_and_closing_note():
    doc = _grammar()
    labels = _labels(doc)
    assert labels[:2] == ["Part I · Chapter I, § 1. Modes of Holding Propositions",
                          "Part I · Chapter I, § 2. Modes of Apprehending Propositions"]
    assert "Part II · Chapter IX. The Illative Sense" in labels
    assert labels[-1] == "Note" and len(labels) == 28
    # "&c;" as printed, which the tag stripper would read as an entity.
    assert "the \u201cJustum et tenacem,\u201d &c; nay further" in _text(doc)
    assert "\u2010\u2010" not in _text(doc)             # its printer's rules, U+2010 hyphens
    assert _note_count(doc) == 56 and (doc.year, doc.notes) == (1870, None)


def test_newman_is_written_in_english_so_his_cards_name_no_translator():
    import card_notes
    import document_facts
    ids = {d.id for d in (_apologia(), _development(), _idea(), _grammar())}
    assert ids <= card_notes.WRITTEN_IN_ENGLISH
    for i in ids:
        assert document_facts.card_translator(
            {"document_id": i, "translation": "", "source_credit": "Sourced via Project "
                                                                   "Gutenberg"}) == ""
    # Any other document with no translation still names none and is refused.
    assert document_facts.card_translator(
        {"document_id": "x", "translation": "",
         "source_credit": "Sourced via Project Gutenberg"}) is None


# --------------------------------------------------------------------------- Cloud, Hilton

def _cloud():
    return _built()["The Cloud of Unknowing"]


def _scale():
    return _built()["The Scale (or Ladder) of Perfection"]


def _treatise():
    return _built()["Treatise Written to a Devout Man"]


def test_cloud_is_the_prayer_prologue_and_75_chapters_with_its_rubrics():
    doc = _cloud()
    labels = _labels(doc)
    assert labels[:3] == ["Prayer on the Prologue", "Prologue",
                          "Chapter 1. Of four degrees of Christian men’s living; and of the "
                          "course of his calling that this book was made unto"]
    assert len(labels) == 77 and labels[-1].startswith("Chapter 75. Of some certain tokens")
    first = _passage(doc, "vii")
    assert _heads(first) == [
        ("HERE BEGINNETH THE FIRST CHAPTER", 1, False),
        ("Of four degrees of Christian men’s living; and of the course of his calling that "
         "this book was made unto.", 1, True)]
    assert first.content.split("\n\n")[2].startswith("Ghostly friend in God")
    # The file leaves chapter 56's title paragraph empty (and repeats 55's div title); the
    # manuscript's table of the chapters names it.
    assert any(l.startswith("Chapter 56. How they be deceived that lean more to the "
                            "curiosity of natural wit") for l in labels)
    text = _text(doc)
    for gone in ("little family of mystical treatises", "Regard, consideration.",
                 "Here Beginneth a Table of the Chapters"):
        assert gone not in text
    assert text.rstrip().endswith("HERE ENDETH THE CLOUD OF UNKNOWING.")
    assert (doc.author, doc.translation) == ("Anonymous", T.UNDERHILL_1922)


def test_scale_is_its_two_books_with_their_printed_headings():
    doc = _scale()
    labels = _labels(doc)
    assert labels[0] == ("Book I, Part I · Chapter I. That the inward State of the Soul "
                         "should be like the outward")
    assert ("Book I, Part I · Chapter XVII. Of a firm and resolute Intent and Purpose "
            "necessary hereto") in labels                        # printed "XV"; its place
    assert any(l.startswith("Book II, Part I · Chapter I, Section I.") for l in labels)
    first = doc.passages[0]
    assert [t for t, _, _ in _heads(first)] == [
        "BOOK I", "PART I", "CHAPTER I: That the inward State of the Soul should be like "
        "the outward"]
    assert "CHAPTER XVII: Of a firm and resolute Intent" in _text(doc)
    text = _text(doc)
    for gone in ("spiritual life of mediaeval England", "Moses plus profecit",
                 "Infinite laud with thankings manifold", "colophon to Wynkyn"):
        assert gone not in text
    # The printer's ending ("Thus finisheth this present book") is not Hilton's.
    assert "Thus finisheth this present book" not in text
    # Every chapter and section line the work prints is in the text, a section printed
    # inside its chapter's body included ("SECTION II: How Hypocrites and Heretics …").
    root = T._read_root(os.path.join(T._SRC, "hilton-ladder.xml"))
    for h in T._div(root, "ii_1").iter():
        if h.tag in ("h4", "h5") and T._text(h):
            line = re.sub(r"^CHAPTER XV:", "CHAPTER XVII:", T._text(h)) \
                if T._text(h).startswith("CHAPTER XV: Of a firm") else T._text(h)
            assert line in text, line
    assert ("Book I, Part I · Chapter XV, Section II. How Hypocrites and Heretics, for want "
            "of Humility, exalt themselves in their Hearts above others") in labels
    assert doc.translation == T.CRESSY_1659
    # The 1901 printing's citations ("1 Cor. 13.", "St Matt. 5.") are footnotes: every
    # one a note opens with (one, after a Latin phrase, stays out, as everywhere).
    refs = [f["text"] for p in doc.passages for f in p.metadata.get("footnotes") or []]
    assert len(refs) == 190 and "1 Cor. 13." in refs and "S. Matt. 5." in refs
    assert {"Cantic. 1.", "Cantic. 2.", "Ezec. 1.", "Ezec. 33.", "Ezec. 40."} <= set(refs)
    # A title the label cuts is not hidden as a repeat of it.
    for p in doc.passages:
        for m in p.metadata.get("headings") or []:
            if m.get("chapter_title"):
                assert p.chapter_label.endswith(p.content[m["at"]:m["end"]].split(": ", 1)[-1]
                                                .rstrip(". "))


def test_treatise_is_its_sixteen_chapters():
    doc = _treatise()
    labels = _labels(doc)
    assert len(labels) == 16 and labels[0].startswith("Chapter I. That he who intends")
    first = doc.passages[0]
    assert [(t, lvl) for t, lvl, _ in _heads(first)][:1] == [("CHAPTER I", 1)]
    assert "Dear Brother in Christ, —There be in the" in first.content
    assert "Written by WALTER HILTON" not in _text(doc)
    assert _text(doc).rstrip().endswith("Amen.")                  # "FINIS." is the printer's


# --------------------------------------------------------------------------- Caussade, de Sales, Chesterton

def _abandonment():
    return _built()["Abandonment, or Absolute Surrender to Divine Providence"]


def _maxims():
    return _built()["Maxims and Counsels of St. Francis de Sales"]


def _st_francis():
    return _built()["St. Francis of Assisi"]


def _conversion():
    return _built()["The Catholic Church and Conversion"]


def test_text_apparatus_ranges_run_to_the_end_and_in_order():
    # The contents name the appendix before the text: the second range is found after the
    # first, not at its first mention.
    texts = ["Title", "APPENDIX.", "Book First.", "a", "b", "APPENDIX.", "Bossuet"]
    T.TEXT_APPARATUS["test.txt"] = ((None, "Book First."), ("APPENDIX.", None))
    try:
        assert T.text_apparatus("test.txt", texts) == {0, 1, 5, 6}
    finally:
        del T.TEXT_APPARATUS["test.txt"]


def test_abandonment_is_ramieres_three_books_with_their_printed_headings():
    doc = _abandonment()
    labels = _labels(doc)
    assert len(labels) == 33
    assert labels[0] == ("Book I · Chapter I. The Sanctity of the Righteous of the Old Law, "
                         "and of Joseph and of Mary herself, consisted in Fidelity to the "
                         "Order of God")
    assert labels[9].startswith("Book II · Chapter I. The Divine Action is everywhere")
    assert labels[-1] == ("Book III · Chapter XII. God assures to Faithful Souls a Glorious "
                          "Victory over the Powers of Earth and Hell")
    first = doc.passages[0]
    assert _heads(first) == [
        ("Book First.", 1, False),
        ("The Nature and Excellence of the Virtue of Holy Abandonment.", 1, False),
        ("CHAPTER I.", 1, False),
        ("The Sanctity of the Righteous of the Old Law, and of Joseph and of Mary herself, "
         "consisted in Fidelity to the Order of God.", 1, True)]
    # A title the label clips stays whole in the text, and shown: it does not repeat the
    # clipped label.
    long = next(p for p in doc.passages if p.chapter_label.startswith("Book II · Chapter IV."))
    assert [c for _, _, c in _heads(long)] == [False, False]
    assert long.content.startswith("CHAPTER IV.\n\nGod reveals Himself to us as Mysteriously, "
                                   "as Adorably, and with as much Reality in the most "
                                   "Ordinary Events as in the great Events of History and "
                                   "the Holy Scriptures.\n\n")
    text = _text(doc)
    for gone in ("FATHER CAUSSADE’S DOCTRINE", "H. RAMIÈRE, S.J.", "Imprimatur", "CONTENTS",
                 "It would be a gross misapprehension", "[1]", "APPENDIX", "BY BOSSUET",
                 "Peace of Heart", "Transcriber"):
        assert gone not in text
    # Ramière's note, at its caller, is counted (rule G).
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 1
    assert "masters in the spiritual life.\n\nThis is the spirituality of all ages" in text
    assert text.rstrip().endswith("the divine action builds the heavenly Jerusalem.")
    assert (doc.year, doc.translation, doc.notes) == (1751, T.MCMAHON_1887,
                                                      T.ABANDONMENT_NOTE)
    assert doc.metadata["gutenberg_ebook"] == 52057


def _paras(*texts):
    from xml.etree.ElementTree import Element
    out = []
    for k, text in enumerate(texts, 1):
        p = Element("p", {"id": f"p{k}"})
        p.text = text
        out.append(p)
    return out


def test_a_note_under_its_caller_goes_back_to_it():
    paras = _paras("Text.[1]", "[1] The editor's note.", "More text.")
    assert T._notes_in_place(paras, set()) == {1}
    note = paras[0].find("note")
    assert (paras[0].text, note.get("n"), note.text, note.tail) == (
        "Text.", "1", "The editor's note.", "")
    # A note with no caller above it is refused, and the apparatus is left alone.
    with pytest.raises(ValueError, match="not under its caller"):
        T._notes_in_place(_paras("Text.[1]", "[1] A note.", "[2] Another."), set())
    assert T._notes_in_place(_paras("Text.[1]", "[1] A note.", "[2] Another."), {2}) == {1}
    # The checks' extractor reads Caussade's note as a note, its caller out of the text.
    from checks import source_text
    path = os.path.join(T._SRC, "pg52057.txt")
    units = source_text.gutenberg_units(path, "../theologians/pg52057.txt")
    notes = [u for u in units if u.region == "note"]
    assert [u.text[:30] for u in notes] == ["[1] It would be a gross misapp"]
    assert not any("[1]" in u.text for u in units if u.region == "body")


def test_maxims_are_the_401_numbered_maxims():
    doc = _maxims()
    assert _labels(doc) == ["Maxims and Counsels"]
    marks = [(t, lvl) for p in doc.passages for t, lvl, _ in _heads(p)]
    assert [t for t, _ in marks] == [f"{n}." for n in range(1, 402)]
    assert {lvl for _, lvl in marks} == {2}
    text = _text(doc)
    assert text.startswith("1.\n\nKeep yourself faithfully in the presence of God;")
    assert text.rstrip().endswith("as your Heavenly Father is perfect.”")
    for gone in ("PIOUS SOUL", "carefully gleaned", "Imprimatur", "LIVE JESUS",
                 "God be Praised", "M. H. Gill", "Transcriber", "="):
        assert gone not in text
    assert (doc.year, doc.translation) == (1622, T.MCMAHON_1884)


def test_st_francis_is_chestertons_ten_chapters():
    doc = _st_francis()
    labels = _labels(doc)
    assert labels == ["Chapter I. The Problem of St. Francis",
                      "Chapter II. The World St. Francis Found",
                      "Chapter III. Francis the Fighter", "Chapter IV. Francis the Builder",
                      "Chapter V. Le Jongleur de Dieu", "Chapter VI. The Little Poor Man",
                      "Chapter VII. The Three Orders", "Chapter VIII. The Mirror of Christ",
                      "Chapter IX. Miracles and Death",
                      "Chapter X. The Testament of St. Francis"]
    assert _heads(doc.passages[0]) == [("Chapter I The Problem of St. Francis", 1, True)]
    text = _text(doc)
    for gone in ("Transcriber", "HODDER AND STOUGHTON", "PEOPLE'S LIBRARY", "General Preface",
                 "ATOMS AND ELECTRONS", "THE WORLD ST. FRANCIS FOUND"):
        assert gone not in text
    assert text.rstrip().endswith("this brief candle burnt out so quickly before his shrine.")
    assert (doc.year, doc.translation) == (1923, None)


def test_conversion_is_its_six_chapters_without_the_series_matter():
    doc = _conversion()
    labels = _labels(doc)
    assert labels == ["Chapter I. Introductory: A New Religion", "Chapter II. The Obvious Blunders",
                      "Chapter III. The Real Obstacles", "Chapter IV. The World Inside Out",
                      "Chapter V. The Exception Proves the Rule",
                      "Chapter VI. A Note on Present Prospects"]
    assert _heads(doc.passages[0]) == [("CHAPTER I", 1, False),
                                       ("INTRODUCTORY: A NEW RELIGION", 1, True)]
    text = _text(doc)
    # Belloc's note as the series' editor, the half-title pages and the repeated title.
    for gone in ("CALVERT SERIES", "EDITOR’S NOTE", "born into the Faith", "Human Spirit",
                 "THE CATHOLIC CHURCH AND CONVERSION", "-----", "Transcriber"):
        assert gone not in text
    for title in ("THE OBVIOUS BLUNDERS", "A NOTE ON PRESENT PROSPECTS"):
        assert text.count(title) == 1                 # under the chapter's number only
    assert text.rstrip().endswith("with the great dome over all.")
    assert (doc.year, doc.translation) == (1926, None)


def test_chestertons_english_originals_name_no_translator():
    import card_notes
    import document_facts
    assert {_st_francis().id, _conversion().id} <= card_notes.WRITTEN_IN_ENGLISH
    for doc in (_st_francis(), _conversion()):
        assert document_facts.card_translator(
            {"document_id": doc.id, "translation": "",
             "source_credit": "Sourced via Project Gutenberg"}) == ""
    # Any other document with no translation still names none and is refused.
    assert document_facts.card_translator(
        {"document_id": "x", "translation": "",
         "source_credit": "Sourced via Project Gutenberg"}) is None


# --------------------------------------------------------------------------- Catena Aurea

def _matthew():
    return _built()["Catena Aurea: Gospel of Matthew"]


def _mark():
    return _built()["Catena Aurea: Gospel of Mark"]


# An excluded author's name as the Catena prints it before a quotation.
_EXCLUDED_NAME = re.compile(r"(?:^|(?<=[.?!\u201d\u2019]\s))(?:Pseudo-Chrys|Psuedo-Chrys|Pseudo-Chyrs|"
                            r"Origen|Origin|Theophylact|Theophlyact|Theophyact|Josephus|Euseb|"
                            r"Theod)\b\.?(?:[^:\n]{0,160}?\s*:|\s*[;\u201d])\s", re.MULTILINE)


def test_catena_reads_every_name_the_file_prints():
    """Every source paragraph that opens with a name is read as a new quotation, so a
    misprinted name never leaves a quotation under the Father before it."""
    from ingest import catena as C
    opens = re.compile(rf"^\[?(?:{C._NAMES})\b", re.IGNORECASE)
    for name in sorted(C.FILES):
        root = T._read_root(os.path.join(T._SRC, name))
        for div in root.iter("div2"):
            raw = {p.get("id"): C._flat(p) for p in div if p.tag == "p"}
            read = {para.pid for para, _ in C._authored(div)}
            for para, named in C._authored(div):
                if para.cls == "normal" and para.pid in raw and opens.match(raw[para.pid]):
                    assert named, (para.pid, raw[para.pid][:60])
            # No paragraph that opens with a name is passed over, whatever its class.
            assert not [pid for pid, text in raw.items() if opens.match(text)
                        and pid not in read], div.get("id")


def test_catena_names_read_to_their_authors():
    from ingest import catena as C
    assert C.label("Chrys., Hom. in Matt., Hom. ii: Or he therefore") == ("Chrysostom", 32)
    assert C.label("Pseudo-Chrys., Hom. in Matt., Hom. i: Matthew")[0] == C.OPUS_IMPERFECTUM
    assert C.label("Gloss. ord.: The full expression")[0] == "Glossa Ordinaria"
    assert C.label("Gloss. interlin.: x")[0] == "Glossa Interlinearis"
    assert C.label("Gloss.: x")[0] == "The Gloss"
    assert C.label("Gregory Nyss.: x")[0] == "Gregory of Nyssa"
    assert C.label("Greg., Hom. in Ev., xii, 1: By")[0] == "Gregory the Great"
    assert C.label("Raban.: x")[0] == C.label("Rabanus: x")[0] == "Rabanus Maurus"
    # The name the label gives, not the editors' identification after it.
    assert C.label("Severianus, ap. Chrysologum, sermon 89: x")[0] == "Severian of Gabala"
    assert C.label("Ambrose, Ambrosiaster, Serm. 12. 1: x")[0] == "Ambrose"
    assert C.label("Greg. Nyss.: x")[0] == C.label("Gregory Nyss.: x")[0] == "Gregory of Nyssa"
    # The file's misprints read as the names they misspell.
    assert C.label("Chyrs.: x")[0] == "Chrysostom"
    assert C.label("Theophlyact: x")[0] == C.label("Theophyact: x")[0] == C.THEOPHYLACT
    assert C.label("Origin: x")[0] == C.ORIGEN
    # The translator's links within a quotation, and Faustus inside Augustine's reply,
    # are no names.
    for text in ("It goes on: \u201cAnd", "There follows: \u201cAnd", "Faustus: Supposing"):
        assert C.label(text) is None
    # A name the file ends with a semicolon or a closing quote.
    assert C.label("Chrys.; That")[0] == C.label("Chrys.\u201d Because")[0] == "Chrysostom"
    assert C.label("Pseudo-Jerome; Or by this")[0] == "Pseudo-Jerome"
    assert C.EXCLUDED == {C.OPUS_IMPERFECTUM, C.ORIGEN, C.THEOPHYLACT, C.JOSEPHUS,
                          C.EUSEBIUS, C.THEODORE}


def test_catena_attributes_every_passage_to_one_father():
    from ingest import catena as C
    for doc, chapters in ((_matthew(), 28), (_mark(), 16)):
        assert len({p.chapter_key for p in doc.passages}) == chapters
        assert all(p.passage_author for p in doc.passages)
        assert not {p.passage_author for p in doc.passages} & C.EXCLUDED
        # No passage holds a second Father's name, at a paragraph's start or after a
        # sentence end: each opens a passage of its own. Contra Faustum's speakers are
        # Augustine's own lines.
        for p in doc.passages:
            for para in p.content.split("\n\n"):
                if para.startswith("Augustine; "):
                    continue
                assert C.label(para) is None, (p.anchor, para[:60])
                assert C._INNER.search(para) is None, (p.anchor, para[:60])
            assert not _EXCLUDED_NAME.search(p.content), p.anchor
            # No editors' source is left over where the name was taken out: a verse
            # number from a reference it held ("5: This text"), a stray stop, a work.
            heads = {p.content[m["at"]:m["end"]] for m in p.metadata.get("headings") or []}
            for para in p.content.split("\n\n"):
                if para not in heads:
                    assert not re.match(r"^(?:\d+:\s|[.;:,]|Hom\.|Hierom\.)", para), \
                        (p.anchor, para[:40])
        assert len({p.reference for p in doc.passages}) == len(doc.passages)
        assert doc.author == "Thomas Aquinas (compiler)"
        assert doc.translation == "Oxford translation, edited by John Henry Newman (1842)"
    # Isidore's letters are Isidore of Pelusium's.
    assert any(p.passage_author == "Isidore of Pelusium" for p in _matthew().passages)
    first = _matthew().passages[0]
    assert (first.passage_author, first.unit_label, first.reference) == (
        "Jerome", "Ver. 1", "Catena Aurea: Gospel of Matthew, Chapter 1, Ver. 1, Jerome")
    assert [(t, lvl) for t, lvl, _ in _heads(first)] == [
        ("Ver. 1. The book of the generation of Jesus Christ, the Son of David, the Son "
         "of Abraham.", 1)]
    assert first.content.split("\n\n")[1].startswith("\u2018The face of a man\u2019")


def test_catena_leaves_out_rule_a_quotations_and_the_editors_brackets():
    from ingest import catena as C
    text = "\n\n".join(p.content for p in _matthew().passages)
    assert "Matthew wrote for the Jews, and in Hebrew" not in text       # Pseudo-Chrys.
    assert "[" not in text and "]" not in text and "ed. note" not in text
    authors = {p.passage_author for p in _mark().passages}
    assert "Bede" in authors and "Pseudo-Jerome" in authors and "Theophylact" not in authors
    # Mark's "Pseudo-Chrys." is Victor of Antioch's catena, kept (Carter, 28 Nov 2026);
    # Matthew's is the Opus imperfectum, left out.
    victor = [p for p in _mark().passages if p.passage_author == C.VICTOR_OF_ANTIOCH]
    assert C.VICTOR_OF_ANTIOCH == "Pseudo-Chrysostom (Victor of Antioch)" and len(victor) == 109
    assert C.VICTOR_OF_ANTIOCH not in {p.passage_author for p in _matthew().passages}
    notes = sum(p.metadata.get("editor_note_count", 0) for p in _matthew().passages)
    refs = [f["text"] for p in _matthew().passages for f in p.metadata.get("footnotes") or []]
    assert notes == 885 and len(refs) == 581 and "Isa 53:8." in refs
    # Faustus speaks inside Augustine's reply to him, under Augustine's name.
    faustus = next(p for p in _matthew().passages if "Faustus; But what if" in p.content)
    assert faustus.passage_author == "Augustine"
    # A bracketed passage the early editions lack is Catena text, its brackets gone.
    bede = next(p for p in _matthew().passages
                if "Beautifully after the disciples have been filled" in p.content)
    assert bede.passage_author == "Bede"


# --------------------------------------------------------------------------- Pascal, Chesterton

def _pensees():
    return _built()["Pensées"]


def _everlasting():
    return _built()["The Everlasting Man"]


def test_pensees_are_the_fourteen_sections_with_brunschvicgs_numbers():
    doc = _pensees()
    labels = _labels(doc)
    assert len(labels) == 14 and labels[0] == "Section I. Thoughts on Mind and on Style"
    assert "Section III. Of the Necessity of the Wager" in labels
    assert labels[-1] == "Section XIV. Appendix: Polemical Fragments"
    text = _text(doc)
    # The sections' titles are the editor's: labels, not text, and nothing is marked.
    assert "SECTION I" not in text and not any(_heads(p) for p in doc.passages)
    assert doc.passages[0].content.startswith("1. The difference between the mathematical")
    assert "233. Infinite—nothing." in text
    assert "translated by W. F. Trotter" not in text                   # the title page
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 233
    refs = [f["text"] for p in doc.passages for f in p.metadata.get("footnotes") or []]
    assert len(refs) == 140 and "Is. 45:15." in refs and "Ps. 119. 36." in refs
    # Four notes the file cites wrongly ("Ps. 167:20.", "Rom. 12:2", "Matt. 18:2.",
    # "John 5:7.").
    assert {"Ps. 147:20.", "Rom. 12:21.", "John 18:4.", "1 John 5:8."} <= set(refs)
    assert not {"Ps. 167:20.", "Rom. 12:2.", "Matt. 18:2.", "John 5:7."} & set(refs)
    assert text.count("II Macc.") == 3 and "Ii Macc" not in text
    assert not text.rstrip().endswith("END")                   # the printer's "THE END"
    assert (doc.year, doc.translation, doc.notes) == (1662, "W. F. Trotter (1910)",
                                                       T.PENSEES_NOTE)


def test_everlasting_man_is_its_parts_conclusion_and_appendices():
    doc = _everlasting()
    labels = _labels(doc)
    assert labels[:3] == ["Prefatory Note", "Introduction. The Plan of This Book",
                          "Part I · Chapter I. The Man in the Cave"]
    # The sixth chapter and the Conclusion, which the file runs into the fifth.
    assert labels[-5:] == ["Part II · Chapter V. The Escape from Paganism",
                           "Part II · Chapter VI. The Five Deaths of the Faith",
                           "Conclusion. The Summary of This Book",
                           "Appendix I. On Prehistoric Man",
                           "Appendix II. On Authority and Accuracy"]
    assert "Part II · Chapter III. The Strangest Story in the World" in labels
    assert len(labels) == 19
    first = next(p for p in doc.passages if p.chapter_label == labels[2])
    assert _heads(first) == [("PART I", 1, False), ("On the Creature Called Man", 1, False),
                             ("I. THE MAN IN THE CAVE", 1, True)]
    sixth = next(p for p in doc.passages if p.chapter_label == labels[-4])
    assert _heads(sixth) == [("VI", 1, False), ("THE FIVE DEATHS OF THE FAITH", 1, True)]
    note = next(p for p in doc.passages if p.chapter_label == "Prefatory Note")
    assert _heads(note) == [("PREFATORY NOTE", 1, True)]
    text = _text(doc)
    # The CCEL file's insertions, none in the 1925 text.
    for gone in ("[Manalive]", "[i.e. Jesus]", "(sic)", "[damned", "journalist[s]"):
        assert gone not in text
    assert "a story I once wrote." in text and "much truer of journalists." in text
    # Four paragraphs the file prints without their full stop stay paragraphs, stopped.
    for end in ("the life of man.", "gods to destroy.", "love of the natural.",
                "clear as crystal."):
        assert any(p.content.endswith(end) or end + "\n\n" in p.content
                   for p in doc.passages), end
    assert "destroy Hannibal" not in text and "crystal But" not in text
    assert "is a demd outline." in text and "THE EVERLASTING MAN" not in text  # title page
    # Swinburne's two stanzas, set side by side in the file, read column by column.
    assert ("'No sign that ever was given\nTo faithful or faithless eyes\nShowed ever beyond "
            "clouds riven\nSo clear a paradise.\nEarth's creeds may be seventy times seven\n"
            "And blood have defiled each creed") in text
    assert doc.translation is None


def test_english_originals_name_no_translator():
    import document_facts
    assert document_facts.card_translator(
        {"document_id": _everlasting().id, "translation": "",
         "source_credit": "Sourced via CCEL.org"}) == ""
    # Any other document with no translation still names none and is refused.
    assert document_facts.card_translator(
        {"document_id": "x", "translation": "", "source_credit": "Sourced via CCEL.org"}) is None


# --------------------------------------------------------------------------- Bernard

def _bernard():
    return _built()["Some Letters of Saint Bernard"]


def test_bernard_is_his_sixty_six_letters_under_their_printed_lines():
    doc = _bernard()
    labels = _labels(doc)
    assert len(labels) == 75                     # 66 letters and Letter LX's 9 chapters
    assert labels[:2] == ["Letter I. To the Canons Regular of Horricourt",
                          "Letter II. To the Monk Adam"]
    assert labels[-2:] == ["Letter LXV. To the Canons of Lyons, on the Conception of S. Mary",
                           "Letter LXVI. To the Patriarch of Jerusalem"]
    # The file's glitches in the address lines: an open bracket, a line break, a comma.
    assert "Letter IX. To Ardutio (or Ardutius), Bishop Elect of Geneva" in labels
    assert "Letter XIII. To the Same Pope, in the Name of Geoffrey, Bishop of Chartres" in labels
    assert "Letter XVIII. To the Same" in labels
    first = doc.passages[1]
    assert _heads(first) == [("LETTER II (A.D. 1126)", 1, False), ("To the Monk Adam", 1, True)]
    # The file prints Letter LXV's number as "XLV"; its place reads.
    lxv = next(p for p in doc.passages if p.chapter_label.startswith("Letter LXV."))
    assert _heads(lxv)[0] == ("LETTER LXV (circa A.D. 1140)", 1, False)
    text = _text(doc)
    for gone in ("NOTE TO THE FOLLOWING TREATISE", "ranked by Horst among the Treatises",
                 "He explains and refutes the dogmas of Abaelard",     # an editors' summary
                 "De Discretione Obedientiæ", "Heroid.",                # notes
                 "[see below", "[sic]", "[otherwise, for us]", "[i.e., the deprivation",
                 "reverse of this", "de vulva", "colloquia", "[restrain]",  # editors' remarks
                 "cited from memory",
                 "BALLANTYNE"):                                         # the colophon
        assert gone not in text
    assert "[by men]" in text                     # the translator's supplied words stay
    assert "lead thee into error (Is. ix. 16). Then I reply" in text
    # The editor's remark on Proverbs in Letter LX is a note: out, counted, its reference a
    # footnote.
    viii = next(p for p in doc.passages if p.chapter_label == "Letter LX · Chapter VIII")
    assert "investigating His sayings. Faithful is the saying" in viii.content
    assert [f["text"] for f in viii.metadata["footnotes"]] == ["Prov. xxv. 2."]
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 81
    # Letter XV prints its address again as its first paragraph, with a note: that
    # paragraph is its heading, and the note is counted; the verse note in XVIII too.
    xv = next(p for p in doc.passages if p.chapter_label.startswith("Letter XV."))
    assert _heads(xv) == [("LETTER XV (circa A.D. 1129)", 1, False),
                          ("To Alvisus, Abbot of Anchin.", 1, True)]
    assert xv.metadata["editor_note_count"] == 1
    xviii = next(p for p in doc.passages if p.chapter_label.startswith("Letter XVIII."))
    assert xviii.metadata["editor_note_count"] == 1
    assert (doc.year, doc.translation) == (1153, T.EALES_1904)


def test_bernards_treatise_against_abaelard_is_letter_lx_in_chapters():
    labels = _labels(_bernard())
    at = labels.index("Letter LX. To the Same, Against Certain Heads of Abaelard’s Heresies")
    assert labels[at + 1:at + 10] == [f"Letter LX · Chapter {n}" for n in (
        "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")]
    second = next(p for p in _bernard().passages if p.chapter_label == "Letter LX · Chapter II")
    assert _heads(second) == [("CHAPTER II", 1, True)]


def test_each_bernard_letter_is_a_work_and_hildeberts_is_his():
    doc = _bernard()
    assert len(doc.works) == 66
    assert [w.author for w in doc.works if w.author != "Bernard of Clairvaux"] == [
        "Hildebert of Lavardin"]
    hildebert = next(w for w in doc.works if w.author == "Hildebert of Lavardin")
    assert hildebert.title.startswith("Letter XXXIV.")
    import document_facts                  # its own date, not Bernard's year
    assert document_facts.work_facts("medieval/theologians-bernard-letters", "xxxvii")[
        "date_display"] == "c. 1130"
    # The treatise's chapters belong to Letter LX's work; no passage is a quotation.
    assert {p.work_key for p in doc.passages if p.chapter_label.startswith("Letter LX ·")} \
        == {"lxiii.ii"}
    assert not any(p.passage_author for p in doc.passages)
    # Letter LXV, against the Conception feast, carries an authority note (Carter, 4 Dec
    # 2026), worded on the card as the CCC 2267 note is.
    import attributions
    import card_notes
    note = attributions.PASSAGE_NOTES[("medieval/theologians-bernard-letters", "lxviii")]
    assert card_notes.PASSAGE_NOTES[note].kind == "authority"
    assert {p.chapter_key for p in doc.passages if p.chapter_label.startswith("Letter LXV.")} \
        == {"lxviii"}
    # The edition's reference forms are read in its notes (S. Luke xxi. 2–4).
    assert "S. Luke xxi. 2–4." in [f["text"] for p in doc.passages
                                   for f in p.metadata.get("footnotes") or []]


# --------------------------------------------------------------------------- Catherine of Siena

def _catherine():
    return _built()["Letters of Catherine Benincasa"]


def test_catherine_letters_are_scudders_seventy_without_her_commentary():
    doc = _catherine()
    labels = _labels(doc)
    assert len(labels) == 70
    assert labels[0] == "Letter 1. To Monna Alessa dei Saracini"
    # Several letters under one heading take one label each, by place.
    assert labels[15:18] == [
        "Letter 16. To Neri di Landoccio dei Pagliaresi",
        "Letter 17. To Neri di Landoccio dei Pagliaresi",
        "Letter 18. To Neri di Landoccio dei Pagliaresi"]
    assert sum(label.endswith("To Gregory XI") for label in labels) == 6
    # Her sections are books over the letters her contents indents under them only.
    assert labels[7] == ("Letters on the Consecrated Life · Letter 8. To Brother William of "
                         "England of the Hermit Brothers of St. Augustine")
    assert labels[12].startswith("Letter 13. To Brother Bartolomeo Dominici")
    assert labels[42].startswith("Letters Written from Rocca d'Orcia · Letter 43.")
    assert labels[-1] == ("Letters Describing the Experience Preceding Death · Letter 70. To "
                          "Master Raimondo of Capua of the Order of the Preachers")
    first = next(p for p in doc.passages if p.chapter_label == labels[7])
    assert _heads(first) == [("LETTERS ON THE CONSECRATED LIFE", 1, False),
                             ("TO BROTHER WILLIAM OF ENGLAND OF THE HERMIT BROTHERS OF ST. "
                              "AUGUSTINE", 1, True)]
    text = _text(doc)
    for gone in ("SCUDDER", "TABLE OF PERSONS", "CHIEF EVENTS", "The young widow of noble family",
                 "So runs the old heading", "Which letter is one of credentials",
                 "Jesus let me still abide", "Then was Faith in a fenestre",
                 "Come del suo voler", "These letters must now speak for themselves"):
        assert gone not in text
    # Daniella's letter is given from its middle, at once under its heading; Raimondo's
    # last-but-one opens at Scudder's omission mark, read out.
    daniella = next(p for p in doc.passages if p.chapter_label.startswith("Letters on the "
                                                                         "Consecrated Life · Letter 9."))
    assert daniella.content.split("\n\n")[1].startswith("Thou seest, then, that such men")
    assert "TO MASTER RAIMONDO OF CAPUA\n\nI was breathless with grief" in text
    assert text.rstrip().endswith("Sweet Jesus, Jesus Love.")
    assert (doc.year, doc.translation, doc.notes) == (1380, T.SCUDDER_1905,
                                                      T.CATHERINE_LETTERS_NOTE)
    assert doc.metadata["gutenberg_ebook"] == 7403


def test_scudders_commentary_is_apparatus_for_the_extractor_too():
    from checks import source_text
    units = source_text.gutenberg_units(os.path.join(T._SRC, "pg7403.txt"),
                                        "../theologians/pg7403.txt")
    body = " ".join(u.text for u in units if u.region == "body")
    assert "So runs the old heading" not in body and "I Catherine" in body
    # The "LETTERS" divider is the edition's, as the build reads it.
    assert [u.region for u in units if u.text == "LETTERS"] == ["apparatus"]
    assert sum(u.region == "heading" for u in units) == sum(
        len(p.metadata.get("headings") or []) for p in _catherine().passages)


def test_a_hyphen_at_a_line_end_joins_the_compound():
    from ingest import gutenberg_text as G
    assert G.paragraphs("the cell of true self-\nknowledge, and\nthe rest--\nthen") == [
        ("the cell of true self-knowledge, and the rest-- then", False)]
    assert "self-knowledge" in _text(_catherine()) and "self- " not in _text(_catherine())
# --------------------------------------------------------------------------- Anselm

def _devotions():
    return _built()["The Devotions of Saint Anselm"]


def test_devotions_leave_out_webbs_proslogion_and_credit_pseudo_anselm():
    doc = _devotions()
    labels = _labels(doc)
    assert labels[0] == "Preface to the Meditations and Prayers"       # Anselm's own
    assert labels[1].startswith("Meditation I · I. That we were created")
    assert "Meditation II. Concerning the Terrors of the Day of Judgment. An Incentive to " \
        "Tears" in labels
    assert labels[-1] == "Letters of Spiritual Counsel · V. To Robert and the Devout Women " \
        "under his Care"
    text = _text(doc)
    # The Proslogion is Deane's in TheoCorpus (one translation per work, Carter 4 Dec 2026).
    assert "PROSLOGION" not in text and "Proslogion" not in labels[0]
    assert "Note on the Argument" not in " ".join(labels)
    for gone in ("INTRODUCTORY NOTE", "though Anselm had a great reputation",
                 "PRINTED BY TURNBULL", "in Gerberon’s edition"):
        assert gone not in text
    # Schmitt's critical edition does not admit four pieces (R1 addendum, 4 Dec 2026).
    # Meditations I and III, Prayers I and II.
    assert {w.work_key for w in doc.works if w.author == "Pseudo-Anselm"} == {
        "iii.iii", "iii.v", "iii.vii.i", "iii.vii.ii"}
    assert len(doc.works) == 14
    assert {w.certainty for w in doc.works if w.author == "Pseudo-Anselm"} == {"pseudonymous"}
    # Meditation I's work is the meditation, not its first section.
    assert next(w for w in doc.works if w.work_key == "iii.iii").title == \
        "Meditation I. Concerning the Dignity and the Misery of Human Nature"
    # A work keeps its title whole where the label clips it (Meditation III).
    assert next(w for w in doc.works if w.work_key == "iii.v").title.endswith(
        "find mercy for all our sins")
    # A title the label clips stays shown (Meditation III).
    m3 = next(p for p in doc.passages if p.chapter_label.startswith("Meditation III."))
    assert not any(m.get("chapter_title") for m in m3.metadata["headings"])
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 174
    assert (doc.year, doc.translation, doc.notes) == (1109, T.WEBB_1903, T.DEVOTIONS_NOTE)


def test_devotions_mark_each_pieces_number_and_title():
    doc = _devotions()
    first = next(p for p in doc.passages if p.chapter_label.startswith("Prayers · I."))
    assert _heads(first) == [("PRAYERS OF ST ANSELM", 1, False), ("I", 1, False),
                             ("A Prayer of Praise and Thanksgiving to God.", 1, True)]
    herlwin = next(p for p in doc.passages if "Herlivin" in p.chapter_label)
    assert _heads(herlwin)[1][2]                        # the label says the printed title
    # The file's stray "e" in Meditation I § III's title is read out, in label and text.
    third = next(p for p in doc.passages if p.chapter_key == "iii.iii.iii")
    assert third.chapter_label.endswith("so long as we have Him within us")
    assert "as e we" not in _text(doc)


def test_devotions_keep_webbs_scripture_references_as_footnotes():
    notes = {f["text"] for p in _devotions().passages
             for f in (p.metadata or {}).get("footnotes") or []}
    # Webb's forms: the Vulgate's "Jerem." and a reference after "Cp.".
    assert {"Jerem. iii. 1.", "Cp. 1 Cor. ix. 7.", "Cp. Prov. xx. 9."} <= notes

# --------------------------------------------------------------------------- Suso

def _wisdom():
    return _built()["A Little Book of Eternal Wisdom"]


def _suso_life():
    return _built()["The Life of Blessed Henry Suso by Himself"]


def test_wisdom_is_hiltons_parable_the_preface_and_three_parts():
    doc = _wisdom()
    assert (doc.author, doc.year) == ("Henry Suso", 1328)
    assert doc.translation == T.ANONYMOUS_1910
    labels = _labels(doc)
    assert labels[:3] == ["The Parable of the Pilgrim", "Blessed Henry Suso’s Preface to His Book",
                          "Part I · Chapter I. How Some Persons Are Unconsciously Attracted by God"]
    assert labels[-1] == "Part III · On Saturday, or At Compline"
    works = [(w.work_key, w.title, w.author) for w in doc.works]
    assert works == [("ii.ii", "The Parable of the Pilgrim", "Walter Hilton"),
                     ("ii.iv", "Preface", "Henry Suso"), ("iv", "Part I", "Henry Suso"),
                     ("v", "Part II", "Henry Suso"),
                     ("vi", "Part III. One Hundred Meditations and Prayers", "Henry Suso")]
    # The preface's closing rubric runs into the book's title: both lead Part I.
    first = next(p for p in doc.passages if p.chapter_key == "iv.i")
    assert _heads(first)[:3] == [("Here ends the Preface, and follows", 2, False),
                                 ("LITTLE BOOK OF ETERNAL WISDOM", 1, False),
                                 ("PART THE FIRST.", 1, False)]
    text = _text(doc)
    # McKenna's foreword, the translator's note and the title page are not Suso's.
    assert "PUBLISHERS TO THE HOLY SEE" not in text
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 14
    # Its nine Scripture notes stay as footnotes, four as the edition meant them.
    notes = [f["text"] for p in doc.passages for f in p.metadata.get("footnotes") or []]
    assert len(notes) == 9
    assert {"Wisd. viii. 2.", "Jer. xxix. 11.", "Psalm cxlv. 2.", "Psalm xxxii. 1."} <= set(notes)


def test_suso_life_chapters_and_the_chapter_printed_inside_another():
    doc = _suso_life()
    assert (doc.author, doc.year, doc.translation) == ("Henry Suso", 1362, T.KNOX_1865)
    labels = _labels(doc)
    assert labels[:2] == ["Prologue", "Chapter I. Introductory"]
    assert len(labels) == 58          # the Prologue and 57 chapters
    # Chapter LIII is printed inside LII's div; it is a chapter of its own.
    assert "Chapter LIII. Maxims, Conformable to Right Reason, for the Guidance of an " \
        "Exterior Man Into His Interior" in labels
    eagle = next(p for p in doc.passages if p.chapter_key == "iii.l")
    assert [h[1] for h in _heads(eagle)] == [1, 1, None]     # a Scripture epigraph
    text = _text(doc)
    assert "THE END." not in text and "ROBSON AND SON" not in text   # the printer's lines
    assert "etc. *" not in text                       # an asterisk that calls no note
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 12
    # Knox's note on the Latin of John i. 3-4 keeps its reference as a footnote.
    notes = [f["text"] for p in doc.passages for f in p.metadata.get("footnotes") or []]
    assert notes == ["John i. 3, 4."]


def test_wisdom_parable_is_dated_and_credited_as_hiltons_english():
    import json

    import card_notes
    works = json.load(open(os.path.join(os.path.dirname(__file__), "..", "registry",
                                        "works.json"), encoding="utf-8"))
    entry = next(e for e in works if e["document_id"] == _wisdom().id)
    parable = next(w for w in entry["works"] if w["work_key"] == "ii.ii")
    assert (parable["author"], parable["year"], parable["date_display"]) == \
        ("Walter Hilton", 1390, "c. 1390")
    # Its record line names Baker's abridgement, not the book's translation, through the
    # publish's own path (where the document carries its published key, `theologians`).
    import dataclasses
    import publication
    (done,), _ = publication.prepare([dataclasses.replace(_wisdom(), collection="theologians")])
    lines = {p.anchor: (p.metadata or {}).get("translator") for p in done.passages}
    assert {a for a, t in lines.items() if t} == {
        "ii.ii", "ii.ii/from-p4", "ii.ii/from-p10", "ii.ii/from-p15"}
    assert lines["ii.ii"] == card_notes.BAKER_ABRIDGEMENT
# --------------------------------------------------------------------------- The Turks

def _turks():
    return _built()["Lectures on the History of the Turks in Their Relation to Europe"]


def test_turks_are_the_notice_nine_lectures_and_two_notes():
    doc = _turks()
    assert (doc.author, doc.year, doc.translation) == ("John Henry Newman", 1854, None)
    labels = _labels(doc)
    assert labels[0] == "Prefatory Notice"
    assert labels[1] == "The Mother Country of the Turks · Lecture I. The Tribes of the North"
    assert labels[9] == "The Prospects of the Turks · Lecture IX. The Future of the Ottomans"
    assert labels[10:] == ["Note on Page 109", "Note on Page 124, etc."]
    first = next(p for p in doc.passages if p.chapter_label == labels[1])
    assert _heads(first) == [("I.", 1, False), ("THE MOTHER COUNTRY OF THE TURKS.", 1, False),
                             ("LECTURE 1.", 1, False), ("The Tribes of the North.", 1, True),
                             ("1.", 2, False)]
    text = _text(doc)
    # The volume's other works (Cicero onward) are not read; the tables are left out.
    assert "MARCUS TULLIUS CICERO" not in text and "OUTLINES OF TURKISH CHRONOLOGY" not in text
    assert "The Tribes of the North                     1" not in text     # the contents
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 92
    notes = [f["text"] for p in doc.passages for f in p.metadata.get("footnotes") or []]
    assert notes == ["Isai. xli. 25: Jer. i. 14; vi. 1, 22; Joel ii. 20."]


# --------------------------------------------------------------------------- Gerontius

def _gerontius():
    return _built()["The Dream of Gerontius"]


def test_gerontius_is_the_poem_in_its_seven_sections_line_by_line():
    doc = _gerontius()
    assert (doc.author, doc.year, doc.translation) == ("John Henry Newman", 1865, None)
    assert _labels(doc) == [f"§ {n}" for n in range(1, 8)]
    first = doc.passages[0]
    assert _heads(first)[:3] == [("THE DREAM OF GERONTIUS", 1, False), ("§ 1", 1, True),
                                 ("GERONTIUS", 2, False)]
    text = _text(doc)
    # The verse keeps its lines, without the line numbers printed in the margin.
    assert ("Jesu, Maria--I am near to death,\nAnd Thou art calling me; I know it now--\n"
            in text)
    assert "my brow,\n(Jesu" in text and "Refuge, Thou,)\nAnd turn" in text
    assert "Kyrie eleïson" in text and "ß" not in text and "Ô" not in text
    assert "… Hark to those sounds!" in text and "890" not in text
    assert "8. Come back, O Lord! how long: and be entreated for Thy servants." in text
    assert text.rstrip().endswith("And I will come and wake thee on the morrow.")
    # Two page breaks the file prints as stanza breaks inside a sentence run on.
    assert "negation and collapse\nOf all that makes me man" in text
    assert "dearly-ransomed soul,\nIn my most loving arms" in text
    # Egan's introduction and notes, and Faber's hymn he prints after them, are not here.
    assert "As a rule, when Cardinal Newman's poetry is mentioned" not in text
    assert "Eternal Years" not in text and "[" not in text
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 26
# --------------------------------------------------------------------------- Catherine of Genoa

def _genoa():
    return _built()["Life and Doctrine of Saint Catherine of Genoa"]


def test_genoa_is_three_works_credited_as_scholarship_holds():
    doc = _genoa()
    assert [(w.work_key, w.title, w.author) for w in doc.works] == [
        ("iv", "Life", "Cattaneo Marabotto and Ettore Vernazza"),
        ("v", "Spiritual Dialogue", "Battista Vernazza"),
        ("vi", "Treatise on Purgatory", "Catherine of Genoa")]
    labels = _labels(doc)
    assert len(labels) == 103
    assert labels[0].startswith("Life · Chapter I. Of the parents and ancestors")
    assert labels[-1].startswith("Treatise on Purgatory · Chapter XVII.")
    assert any(l.startswith("Spiritual Dialogue · Second Part · Chapter I.") for l in labels)
    first = doc.passages[0]
    assert [(t, lvl) for t, lvl, _ in _heads(first)] == [
        ("LIFE AND DOCTRINE OF SAINT CATHERINE OF GENOA", 1), ("CHAPTER I", 1),
        ("Of the parents and ancestors of the blessed Catherine, and how at eight years of "
         "age she began to do penance; her gift of prayer, and of her desire to enter into "
         "religion, and her marriage against her will.", 1)]
    text = _text(doc)
    for gone in ("INTRODUCTION", "publication of the Life of St Catherine of Genoa",
                 "In the first part St. Catherine relates", "THE END"):
        assert gone not in text
    assert (doc.year, doc.translation, doc.notes) == (1551, T.ANONYMOUS_1907, T.GENOA_NOTE)

    # The file's "CHAPTER XLL", between XL and XLII, reads XLI in label and text.
    assert any(label.startswith("Life · Chapter XLI. In what manner") for label in labels)
    assert "CHAPTER XLL" not in _text(doc)
# --------------------------------------------------------------------------- Tauler

def _tauler():
    return _built()["The Inner Way"]


def test_tauler_is_only_the_1498_sermons_and_the_instructions():
    doc = _tauler()
    assert (doc.author, doc.year, doc.translation) == (
        "John Tauler", 1361, "Arthur Wollaston Hutton (1901)")
    labels = _labels(doc)
    numbers = [label.split(".")[0] for label in labels]
    # Carter, 4 Dec 2026: the sermons of the Leipzig edition of 1498 only.
    assert numbers == ["Sermon " + n for n in (
        "II", "III", "X", "XI", "XIV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXII",
        "XXIII", "XXIV", "XXV", "XXXV", "XXXVI")] + ["Instruction I", "Instruction II",
                                                     "Instruction III"]
    assert labels[0] == "Sermon II. On St Barbara’s Day, or That of Any Other Holy Virgin"
    first = doc.passages[0]
    assert [(t, lvl, title) for t, lvl, title in _heads(first)][:2] == [
        ("SERMON II", 1, False),
        ("ON ST BARBARA’S DAY, OR THAT OF ANY OTHER HOLY VIRGIN", 1, True)]
    text = _text(doc)
    # Each sermon's Latin text goes (rule E); its English follows. The printer's line too.
    assert "Dilectus meus loquitur" not in text and "My beloved speaketh to me" in text
    assert "TURNBULL AND SPEARS" not in text
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 13
    notes = [f["text"] for p in doc.passages for f in p.metadata.get("footnotes") or []]
    assert len(notes) == 11 and "Matt. xi. 11." in notes      # printed "Matt. xi. II."
    assert "Gal. vi. 14." in notes and "Eph. vi. 14." not in notes   # printed "Eph."


# --------------------------------------------------------------------------- Ruusbroec

def _ruusbroec():
    return _built()["The Adornment of the Spiritual Marriage, The Sparkling Stone, "
                    "The Book of Supreme Truth"]


def test_ruusbroec_is_three_works_with_the_adornments_books():
    doc = _ruusbroec()
    assert (doc.author, doc.year, doc.translation) == (
        "John of Ruusbroec", 1381, "C. A. Wynschenk Dom (1916)")
    assert [(w.work_key, w.title) for w in doc.works] == [
        ("iv", "The Adornment of the Spiritual Marriage"), ("v", "The Sparkling Stone"),
        ("vi", "The Book of Supreme Truth")]
    labels = _labels(doc)
    assert labels[0] == "The Adornment of the Spiritual Marriage · The First Book · Prologue"
    assert ("The Adornment of the Spiritual Marriage · The First Book · Chapter IX. Showing "
            "What Christ Will Do in the Day of Doom") in labels
    assert "The Sparkling Stone · Prologue" in labels
    assert labels[-1].startswith("The Book of Supreme Truth · Chapter XIV.")
    first = doc.passages[0]
    assert _heads(first) == [("THE ADORNMENT OF THE SPIRITUAL MARRIAGE", 1, False),
                             ("HERE BEGINS", 1, False), ("THE FIRST BOOK", 1, False),
                             ("PROLOGUE", 1, True)]
    text = _text(doc)
    # The text in Latin goes (rule E); its English follows. Underhill's introduction too.
    assert "Ecce sponsus" not in text and text.find("Behold, the Bridegroom cometh") > 0
    assert "Showing WHAT" not in text
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 51
    # The headings printed between Book II, LXIII's paragraphs stay, level 2; the lines
    # closing a book or a work go.
    inner = [doc_p.content[m["at"]:m["end"]] for doc_p in doc.passages
             if doc_p.chapter_key == "iv.ii.lxiv" for m in doc_p.metadata.get("headings") or []
             if m.get("level") == 2]
    assert inner[0] == "The Gift of Fear" and inner[-1] == "The Gift of Wisdom" and len(inner) == 7
    assert "HERE ENDS" not in text and "end of the first book" not in text.lower()


# --------------------------------------------------------------------------- Rolle

def _rolle():
    return _built()["The Fire of Love and The Mending of Life"]


def test_rolle_is_the_fire_of_love_and_the_mending_of_life():
    doc = _rolle()
    assert (doc.author, doc.year) == ("Richard Rolle", 1349)
    assert [(w.work_key, w.title) for w in doc.works] == [
        ("viii", "The Fire of Love"), ("ix", "The Mending of Life")]
    labels = _labels(doc)
    assert labels[0] == "The Fire of Love · Prologue"
    assert labels[1] == ("The Fire of Love · Book I · Chapter I. Of Man\u2019s Turning to God; "
                         "and What Helps and What Lets His Turning")
    assert labels[-1] == "The Mending of Life · Chapter XII. Of Contemplation"
    first = next(p for p in doc.passages if p.chapter_key == "viii.i.i")
    assert _heads(first)[-1] == (
        "OF MAN\u2019S TURNING TO GOD; AND WHAT HELPS AND WHAT LETS HIS TURNING.", 1, True)
    text = _text(doc)
    # Comper's apparatus, the nuns' Legenda and Miracles, Misyn's prologue and colophons.
    for gone in ("PROLOGUE OF RICHARD MISYN", "LECTION", "Explicit liber", "Thus endys",
                 "Sister Margaret, coveting", "NOTES"):
        assert gone not in text, gone
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 11
    # Comper left out a passage of Book I, ch. xii; her note says so, and goes (rule G).
    import attributions
    assert attributions.PASSAGE_NOTES[("medieval/theologians-rolle-fire", "viii.i.xii")] \
        == "The modern editor left out a short passage of this chapter."


# --------------------------------------------------------------------------- The Cell

def _cell():
    return _built()["The Cell of Self-Knowledge"]


def test_cell_is_six_treatises_credited_by_author():
    doc = _cell()
    assert [(w.work_key, w.title, w.author) for w in doc.works] == [
        ("iii", "A Treatise Named Benjamin", "Anonymous"),
        ("iv", "Doctrines of St. Katherin of Seenes", "Catherine of Siena"),
        ("vi", "Of the Song of Angels", "Walter Hilton"),
        ("vii", "An Epistle of Prayer", "Anonymous"),
        ("viii", "An Epistle of Discretion", "Anonymous"),
        ("ix", "Of Discerning of Spirits", "Anonymous")]
    labels = _labels(doc)
    assert labels[:2] == ["A Treatise Named Benjamin · Prologue",
                          "A Treatise Named Benjamin · Capitulum I. How the Virtue of Dread "
                          "Riseth in the Affection"]
    assert labels[-5:] == ["Doctrines of St. Katherin of Seenes", "Of the Song of Angels",
                           "An Epistle of Prayer", "An Epistle of Discretion",
                           "Of Discerning of Spirits"]
    text = _text(doc)
    assert "Margery" not in text                        # the third treatise is left out
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 276


# --------------------------------------------------------------------------- Mechthild

def _mechthild():
    return _built()["The Flowing Light of the Godhead (selections)"]


def test_mechthild_is_only_bevans_selections_from_her_book():
    doc = _mechthild()
    assert (doc.author, doc.year, doc.translation) == (
        "Mechthild of Magdeburg", 1282, "Frances Bevan (1896)")
    labels = _labels(doc)
    assert labels[0] == "How God is to be Praised for Eight Things"
    assert labels[-1] == "The Last Poem"
    assert "How the Soul receiveth God, and how God receiveth the Soul" in labels  # centred
    # A title wrapped onto a centred second line is one title, not two lines of verse.
    assert ("How the Bride casts away the Solace of Created Things, and seeks only the "
            "Comfort of God") in labels
    assert len(labels) == 39
    text = _text(doc)
    # Her verse keeps its lines; Bevan's own chapters, which quote her, are not here.
    assert "O Dew, abundant from the depths of Heaven;\nO sweet white Flower" in text
    for gone in ("The Cloister of Hellfde", "Gertrude von Hackeborn was not one",
                 "The seven books which compose", "Matilda was fifty-three years old",
                 "The parable proceeds to relate", "How did Matilda die",
                 "But of the heavenly Paradise Matilda only says", "THE END."):
        assert gone not in text, gone


# --------------------------------------------------------------------------- Benson


def test_paradoxes_are_the_sermons_with_their_texts():
    doc = _built()["Paradoxes of Catholicism"]
    labels = _labels(doc)
    assert labels[:4] == ["Preface", "Introductory · (i) Jesus Christ, God and Man",
                          "Introductory · (ii) The Catholic Church, Divine and Human",
                          "I. Peace and War"]
    assert "X. The Seven Words · The Fifth Word" in labels
    assert labels[-1] == "XI. Life and Death" and len(labels) == 21
    assert (doc.year, doc.translation) == (1913, None)
    # A sermon's number and title lead it; the texts under them are epigraphs.
    first = next(p for p in doc.passages if p.chapter_label == "I. Peace and War")
    assert [(t, lvl) for t, lvl, _ in _heads(first)] == [
        ("I", 1), ("PEACE AND WAR", 1),
        ("Blessed are the peacemakers; for they shall be called the children of God.--MATT. "
         "V. 9.", None),
        ("Do not think that I am come to send peace on earth; I came not to send peace but "
         "the sword.--MATT. X. 34.", None)]
    text = _text(doc)
    for gone in ("CONTENTS", "Produced by", "Italics have been used", "Professor Huxley", "_"):
        assert gone not in text, gone
    # His unheaded preface, signed, is the first chapter.
    assert doc.passages[0].content.startswith("These sermons (which the following pages contain "
                                              "in a much abbreviated form)")
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 4


# --------------------------------------------------------------------------- Manning


def test_grounds_of_faith_is_the_four_lectures_with_their_text():
    doc = _built()["The Grounds of Faith"]
    assert _labels(doc) == [
        "Lecture I. Revealed Truth Definite and Certain",
        "Lecture II. The Church a Historical Witness",
        "Lecture III. The Church a Divine Witness",
        "Lecture IV. Rationalism the Legitimate Consequence of Private Judgment"]
    assert (doc.year, doc.translation) == (1852, None)
    # Each lecture's lines lead it; St John xvii. 3 under them is an epigraph.
    second = next(p for p in doc.passages if p.chapter_label.startswith("Lecture II."))
    assert _heads(second) == [
        ("LECTURE II.", 1, False), ("THE CHURCH A HISTORICAL WITNESS.", 1, True),
        ("ST. JOHN xvii. 3.", None, False),
        ("“This is life everlasting, that they may know Thee, the only true God, and "
         "Jesus Christ whom Thou hast sent.”", None, False)]
    text = _text(doc)
    assert "it will be well to re-state the conclusions" in text   # the file's "re-stale"
    # Words the file splits at the print's line ends, and its misreadings, read as meant;
    # a line-end pair that is two words stays.
    for meant in ("assailed the doctrine of the Godhead", "Church of England,”",
                  "the only worship not of this world", "from the Council of Arles"):
        assert meant in " ".join(text.split()), meant
    assert "if the Spirit of truth be come to guide" in " ".join(text.split())
    # A section's Roman number keeps its capitals ("II.", not "Ii.").
    assert "\n\nII. But, further, it is evident" in text
    assert "\n\nIII. And now we must advance" in text
    for gone in ("NINTH EDITION", "CONTENTS", "THE END", "ed. Oxon."):   # a note
        assert gone not in text, gone
    # Manning's notes are counted; their Scripture references stay as footnotes.
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 9
    assert sum(len(p.metadata.get("footnotes") or []) for p in doc.passages) == 7


# --------------------------------------------------------------------------- Benson's Lourdes


def test_lourdes_is_the_preface_and_nine_chapters():
    doc = _built()["Lourdes"]
    assert _labels(doc) == ["Preface", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"]
    assert (doc.year, doc.translation) == (1914, None)
    text = _text(doc)
    for gone in ("Nihil Obstat", "LIST OF ILLUSTRATIONS", "Frontispiece", "Transcriber",
                 "The epithet is deliberate"):
        assert gone not in text, gone
    assert "“Jésus, ayez pitié de nous!--ayez pitié de nous!”" in text or \
        '"Jésus, ayez pitié de nous!--ayez pitié de nous!"' in text
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 7


# --------------------------------------------------------------------------- Gibbons


def test_faith_of_our_fathers_is_the_prefaces_introduction_and_chapters():
    doc = _built()["The Faith of Our Fathers"]
    labels = _labels(doc)
    assert labels[:5] == ["Preface to the Eleventh Edition",
                          "Preface to the Forty-Seventh Edition", "Preface",
                          "Preface to Eighty-Third Revised Edition", "Introduction"]
    assert labels[5] == "Chapter I. The Blessed Trinity, the Incarnation, Etc."
    assert labels[-1] == "Chapter XXXI. Matrimony" and len(labels) == 36
    assert ("Chapter XIX. Grace—The Sacraments—Original Sin—Baptism—Its Necessity—Its "
            "Effects—Manner of Baptizing") in labels
    assert (doc.year, doc.translation) == (1876, None)
    # A chapter's number and title lead it; a section is level 2.
    twelfth = next(p for p in doc.passages if p.chapter_label.startswith("Chapter XII."))
    assert _heads(twelfth) == [("Chapter XII.", 1, False),
                               ("TEMPORAL POWER OF THE POPES.", 1, True),
                               ("I. How The Popes Acquired Temporal Power.", 2, False)]
    text = _text(doc)
    for gone in ("Ninety-third Carefully Revised", "Affectionately Dedicated",
                 "Abraham, dear to Jehovah", "Dryden, Hind and Panther"):
        assert gone not in text, gone
    # Chapter V's table, set in three columns, reads a cell to a paragraph, in order.
    assert ("1. Our Savior gives pre-eminence to Peter over the other Apostles: “I will "
            "give to thee the keys of the kingdom of heaven.”") in text
    assert ("\n\nThe Catholic Church gives the primacy of honor and jurisdiction to Peter and "
            "to his successors.\n\nAll other Christian communions practically deny Peter’s "
            "supremacy over the other Apostles.") in text
    # Gibbons's notes are counted; their Scripture references stay as footnotes.
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 545
    notes = [f["text"] for p in doc.passages for f in p.metadata.get("footnotes") or []]
    assert len(notes) == 380
    # Its Douay forms: a dotted Roman book number, a reference after ", and".
    for ref in ("II. Cor. iv. 17.", "IV. Kings v.", "I. Cor. x. 16, and xi. 23-29."):
        assert ref in notes, ref
    # Chapter V's table of the sects, its rows unbroken by blank lines: a row to a
    # paragraph, its cells as printed.
    assert ("\n\nMethodist Episcopal — England — John Wesley — 1739 — Rev. Nathan Bangs in "
            "“History of all Denominations.”\n\n") in text
    # Chapter XXVI's tables of figures: a row to a paragraph.
    assert "\n\nFrance: 31\n\nEngland: 4\n\n" in text
    assert "\n\nItaly 5.1\n\nSpain 5.5\n\n" in text
    # Chapter XXVI's convictions table: its heads joined, a row to a paragraph.
    assert ("Convictions (and sentences to death). Executions.\n\n1864.--France 9 5\n\n"
            "1867.--England and Wales 27 10\n\nIreland 3 0") in text


def test_unfold_columns_reads_a_table_column_by_column():
    from ingest.gutenberg_text import unfold_columns
    text = ("Before.\n\nOne.      Two.\n\n1. a b    c d\ne f       g\n\n2. h      i\n\n"
            "After the table, a sentence.\n")
    assert unfold_columns(text, "One.      Two.", (0, 10)) == (
        "Before.\n\nOne.      Two.\n\n1. a b\ne f\n\nc d\ng\n\n2. h\n\ni\n\n"
        "After the table, a sentence.\n")


def test_a_book_fix_not_found_is_an_error():
    from ingest.gutenberg_text import book_text
    raw = "*** START OF THE PROJECT GUTENBERG EBOOK X ***\nText.\n*** END OF THE PROJECT GUTENBERG EBOOK X ***\n"
    assert book_text(raw, fixes=(("Text.", "Read."),)).strip() == "Read."
    with pytest.raises(ValueError):
        book_text(raw, fixes=(("Missing.", "Read."),))


# --------------------------------------------------------------------------- Rickaby


def test_moral_philosophy_is_the_prefaces_and_three_parts():
    doc = _built()["Moral Philosophy: Ethics, Deontology and Natural Law"]
    labels = _labels(doc)
    assert labels[:4] == ["Preface (1905)", "Preface to the Fourth Edition (1918)",
                          "Addenda et Corrigenda",
                          "Part I. Ethics · Chapter I. Of the Object-matter and Partition of "
                          "Moral Philosophy"]
    assert "Part III. Natural Law · Chapter I. Of Duties to God" in labels   # the file's "OF"
    assert labels[-1] == "Part III. Natural Law · Appendix" and len(labels) == 22
    assert (doc.year, doc.translation) == (1892, None)
    text = _text(doc)
    for gone in ("Illustration", "A-----", "Footnote", "INDEX"):
        assert gone not in text, gone
    # The formula under the diagram is set as a line of text.
    assert "EV varies (UC. AE) / AU." in text
    # The Appendix's closing note is marked, level 2.
    appendix = [p for p in doc.passages if p.chapter_label.endswith("Appendix")]
    assert ("NOTE ON ROUSSEAU.", 2) in [(p.content[m["at"]:m["end"]], m.get("level"))
                                        for p in appendix for m in p.metadata.get("headings") or []]
    # The notes the file prints on adjacent lines, and the one whose caller it lost, are all
    # counted.
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 21


def test_moral_philosophy_carries_the_corrigenda():
    """Each correction of the 1918 Addenda et Corrigenda that the text can place is
    applied, and its entry leaves the chapter; his additions stay."""
    from ingest.theologians import RICKABY_CORRECTED, TEXT_FIXES
    doc = _built()["Moral Philosophy: Ethics, Deontology and Natural Law"]
    text = _text(doc)
    for (file, _), fixes in TEXT_FIXES.items():
        if file == "pg8103.txt":
            for printed, read in fixes:
                assert read in text and printed not in text, read
    addenda = "\n".join(p.content for p in doc.passages
                        if p.chapter_label == "Addenda et Corrigenda")
    for page in RICKABY_CORRECTED:
        assert f"\n{page}" not in "\n" + addenda, page
    for kept in ("p. 31. Aristotle calls the end", "p. 151. Rewrite the Note thus",
                 "p. 338. To the Readings add"):
        assert kept in addenda, kept


# --------------------------------------------------------------------------- Belloc


def test_europe_and_the_faith_is_the_introduction_and_ten_chapters():
    doc = _built()["Europe and the Faith"]
    labels = _labels(doc)
    assert labels[0] == "Introduction. The Catholic Conscience of History"
    assert "III. What Was the “Fall” of the Roman Empire?" in labels
    assert labels[-1] == "X. Conclusion" and len(labels) == 11
    assert (doc.year, doc.translation) == (1920, None)
    text = _text(doc)
    for gone in ("Sine auctoritate", "Footnote", "The Muratorian Fragment is older", "[1]"):
        assert gone not in text, gone
    # His notes stood inside his paragraphs; the text closes up where each was.
    assert "long before the third century the Catholic Church" in text
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 26


def test_embedded_notes_are_taken_out_and_numbered():
    import re as _re
    from ingest import gutenberg_text as G
    style = G.NoteStyle(embedded=_re.compile(r"\s?\[Footnote: (.*?)\]", _re.S))
    paras, notes = G.split_notes([("One [Footnote: a\nnote.] two.", False),
                                  ("Three [Footnote: b.]", False)], style)
    assert paras == [("One[1] two.", False), ("Three[2]", False)]
    assert notes == [("1", "a note.", 1), ("2", "b.", 2)]


# --------------------------------------------------------------------------- Campion


def test_ten_reasons_is_the_translation_only():
    doc = _built()["Ten Reasons"]
    labels = _labels(doc)
    assert labels[:2] == ["Preface", "First Reason. Holy Writ"]
    assert labels[-1] == "Conclusion" and len(labels) == 12
    assert (doc.year, doc.translation) == (1581, "Joseph Rickaby (1910)")
    text = _text(doc)
    # Pollen's introduction, the Latin text and the translator's preface are out.
    for gone in ("Mark Anthony Muret", "EPISTOLA", "This is no dry controversial divinity",
                 "transcriber", "THE END"):
        assert gone not in text, gone
    assert "men of letters [lilleratorum] and call him" in text
    # Rickaby's seven notes are counted at their callers in the translation.
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 7
    assert "[1]" not in text


def test_notes_are_read_from_their_begin():
    import re as _re
    from ingest import gutenberg_text as G
    style = G.NoteStyle(note=_re.compile(r"^\[Footnote (\d+): (.*?)\]$", _re.S), inline=True,
                        begin="B")
    paras, notes = G.split_notes([("A[1]", False), ("[Footnote 1: old.]", False), ("B", False),
                                  ("C[1]", False), ("[Footnote 1: new.]", False)], style)
    assert [t for t, _ in paras] == ["A[1]", "[Footnote 1: old.]", "B", "C[1]"]
    calls = G.match_notes([t for t, _ in paras], notes, style)
    assert list(calls) == [(3, 1)] and calls[(3, 1)][0] == "new."


# --------------------------------------------------------------------------- Belloc's History


def test_catholic_church_and_history_is_the_editors_preface_and_four_chapters():
    doc = _built()["The Catholic Church and History"]
    assert _labels(doc) == ["Editor’s Preface", "I", "II", "III", "IV"]
    assert (doc.year, doc.translation) == (1926, None)
    # Chapter IV's parts are level 2, their arguments level 3.
    marks = [(p.content[m["at"]:m["end"]], m.get("level")) for p in doc.passages
             for m in p.metadata.get("headings") or [] if m.get("level", 1) > 1]
    assert marks == [("(I) THE MINOR OR MORAL ARGUMENT", 2),
                     ("(a) That the Church has been historically wrong upon a number of "
                      "facts: a Divine Authority would not go wrong in this fashion.", 3),
                     ("(b) That the Church has maintained error after knowing it to be error: "
                      "that it has lied.", 3),
                     ("(c) That the Church is organised, therefore not of divine character.", 3),
                     ("II. THE MAJOR OR INTELLECTUAL ARGUMENT", 2),
                     ("(a) The Protestant argument from History.", 3),
                     ("(b) The Sceptical or Pagan objection from History.", 3)]
    text = _text(doc)
    for gone in ("CALVERT", "Imprimatur", "⎧", "Transcriber", "Dr. Lightfoot",
                 "The object of the author has been"):
        assert gone not in text, gone
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 8


# --------------------------------------------------------------------------- Jarrett


def test_abiding_presence_is_jarretts_preface_and_chapters_without_the_encyclical():
    doc = _built()["The Abiding Presence of the Holy Ghost in the Soul"]
    labels = _labels(doc)
    assert labels[:3] == ["Preface", "God's Presence", "Degrees of God's Presence"]
    assert labels[-1] == "Grace" and len(labels) == 27
    assert (doc.year, doc.translation) == (1918, None)
    text = _text(doc)
    # Leo XIII's encyclical, which the book prints first, is out (the corpus holds it).
    for gone in ("VENERABLE BRETHREN", "LEO XIII, POPE", "IMPRIMATUR", "TABLE OF CONTENTS"):
        assert gone not in text, gone
    assert "BEDE JARRETT, O. P." in text                      # the preface's signature


# --------------------------------------------------------------------------- Balmes


def test_balmes_is_the_preface_the_chapters_and_the_notes():
    doc = _built()["Protestantism and Catholicity Compared in Their Effects on the "
                   "Civilization of Europe"]
    labels = _labels(doc)
    assert labels[:2] == ["Author's Preface", "Chapter I. Name and Nature of Protestantism"]
    assert "Chapter VIII. Fanaticism--Its Definition.--Fanaticism in the Catholic Church" in labels
    assert labels[73:75] == ["Chapter LXXIII. Summary.--Declaration of the Author",
                             "Notes · Note 1"]
    i = labels.index("Notes · Appendix. A few words on Puigblanch, Villeneuve, and Llorente")
    assert labels[i - 1:i + 2:2] == ["Notes · Note 26", "Notes · Note 27"]
    assert labels[-1] == "Notes · Note 41" and len(labels) == 116
    assert (doc.year, doc.translation) == (1844, T.HANFORD_KERSHAW_1851)
    text = _text(doc)
    # The transcriber's callers leave; Balmes's own words around them stay.
    assert not re.search(r"\[(\d+|[a-zA-Z])\]", text)
    assert "(See note at the end of the vol.)" in text
    for gone in ("PREFACE TO THE AMERICAN EDITION", "NOTICE OF THE AUTHOR", "TABLE OF",
                 "NOTE (a)", "INDEX", "Transcriber", "DIVUS THOMAS", "EPISTOLA CCCLXX",
                 "Hic Sanctus Doctor", "Os homini sublime dedit"):
        assert gone not in text, gone
    assert sum(p.metadata.get("editor_note_count", 0) for p in doc.passages) == 14
    # Inside a note, a heading is level 2; a letter's signature in capitals is text.
    marked = {(p.content[m["at"]:m["end"]], m.get("level")) for p in doc.passages
              for m in p.metadata.get("headings") or []}
    assert ("TITLES OF THE POPE.", 2) in marked
    assert not any(h.startswith("LOUIS, CARDINAL") for h, _ in marked)


def test_balmes_withholds_exactly_his_untranslated_paragraphs():
    """`_BALMES_FOREIGN` is what rule E's test finds mostly foreign, æ and œ read as ae and
    oe; `_BALMES_LATIN` are Latin paragraphs it reads as English, Latin's "in" being an
    English word to it, and headings over Latin only."""
    from checks.language import _ENGLISH, mostly_foreign
    from ingest import gutenberg_text as G
    from normalize.text import _LIGATURES
    work = next(w for w in T.WORKS if w.file == "pg50436.txt")
    root = G.read_root(os.path.join(T._SRC, work.file), work.note_style)
    texts = [T._text(p) for p in root[0]]
    apparatus = T.text_apparatus(work.file, texts)
    found = {k + 1 for k, t in enumerate(texts)
             if k not in apparatus and mostly_foreign(t.translate(_LIGATURES))}
    assert found - set(T._BALMES_KEPT) == set(T._BALMES_FOREIGN)
    assert set(T._BALMES_KEPT) <= found
    # A Latin paragraph or heading withheld holds no English word that Latin lacks.
    for k in T._BALMES_LATIN:
        words = re.findall(r"[^\W\d_]+", texts[k - 1].translate(_LIGATURES).lower())
        assert not [w for w in words if w in _ENGLISH
                    and w not in ("in", "a", "his", "non", "sit", "i")], texts[k - 1][:60]
    # Balmes's English before a quotation stays.
    text = _text(_built()["Protestantism and Catholicity Compared in Their Effects on the "
                          "Civilization of Europe"])
    for kept in ("Plato also lays down various rules with respect to the relations",
                 "The following inscription is placed at the head of the 1st chapter",
                 "says he in his letter 192"):
        assert kept in text, kept
    for gone in ("Quare octo argumentis", "in Monologuium", "Incipit prooemium"):
        assert gone not in text, gone


def _fp(volume: str):
    return _built()[f"Fundamental Philosophy, Volume {volume}"]


def test_fundamental_philosophy_is_a_document_a_volume():
    one, two = _fp("I"), _fp("II")
    for doc in (one, two):
        assert (doc.author, doc.year, doc.translation) == ("Jaime Balmes", 1846, T.BROWNSON_1856)
    labels = _labels(one)
    assert labels[:2] == ["Book I. On Certainty · Chapter I. Importance and Utility of the "
                          "Question of Certainty",
                          "Book I. On Certainty · Chapter II. True State of the Question"]
    # The title misprinted "I THINK: ITS--ANALYSIS." is labelled as the contents print it.
    assert ("Book I. On Certainty · Chapter XIX. Value of the Principle, I Think:--Its "
            "Analysis") in labels
    assert labels[85:88] == [
        "Book III. Extension and Space · Chapter XXXIV. Conclusion and Summing Up",
        "Notes to Book I · On Chapter I", "Notes to Book I · On Chapter II"]
    assert "Notes to Book I · On Chapters XXX and XXXI" in labels
    assert labels[-4:] == ["Note to Book II · On Chapter II", "Notes to Book III · On Chapter X",
                           "Notes to Book III · On Chapter XVII",
                           "Notes to Book III · On Chapter XIX"] and len(labels) == 118
    labels = _labels(two)
    assert labels[0] == "Book IV. On Ideas · Chapter I. Cursory View of Sensism"
    assert labels[-5:] == ["Book X. Necessity and Causality · Chapter XXI. A Glance at the Work",
                           "Notes to Book VII · On Chapter I", "Notes to Book VII · On Chapter IV",
                           "Note to Book VIII · Note", "Note to Book IX · Note"]
    assert len(labels) == 135
    # The Book's number and subject lead its first chapter with the chapter's own heading.
    marked = {(p.content[m["at"]:m["end"]], m.get("level")) for d in (one, two)
              for p in d.passages for m in p.metadata.get("headings") or []}
    for head in ("BOOK FIRST.", "ON CERTAINTY.", "CHAPTER I.", "BOOK TENTH.",
                 "NOTES TO BOOK FIRST.", "ON CHAPTER I.", "NOTE TO BOOK EIGHTH."):
        assert (head, 1) in marked, head
    assert ("FIRST PROPOSITION.", 2) in marked
    assert not {h for h, _ in marked} & {"M … N.", "not-A … A."}       # a figure's lines
    text = _text(one) + _text(two)
    for gone in ("CONTENTS OF VOL", "O. A. BROWNSON", "Sadlier", "END OF VOL", "THE END.",
                 "Transcriber", "FUNDAMENTAL PHILOSOPHY.", "Clarke Answered:",
                 "Reply of Leibnitz", "Grundlage der gesammten"):
        assert gone not in text, gone
    assert not re.search(r"\[\d+\]", text)                 # the footnotes (rule G)
    assert "created the world from nothing.(1)" in text      # a caller to his notes stays
    assert "our organs to objects" in text and "[to]" not in text
    # Rows of dots stay, as ellipses, and the paragraphs around them stay apart.
    for kept in ("\n\n… e, d, c, b, | a, b, c, d, e, …\n\n", "series a, b, c, d, e, …\n\n",
                 "supposed in the me …\n\n… \"The conception", "it.\"\n\n… \"If me = me",
                 "\n\nnot-A … A.\n\nM … N.\n\n", "E. F. … the motion of A",
                 "a, b, c, d, e …. According"):
        assert kept in _text(two), kept
    assert [sum(p.metadata.get("editor_note_count", 0) for p in d.passages)
            for d in (one, two)] == [60, 99]


def test_fundamental_philosophy_withholds_exactly_its_untranslated_paragraphs():
    """`_BALMES_FP_FOREIGN` is what rule E's test finds mostly foreign, æ and œ read as ae
    and oe; `_BALMES_FP_LATIN` are Latin it reads as English and the speakers' lines over
    the letters of Leibniz and Clarke."""
    from checks.language import mostly_foreign
    from ingest import gutenberg_text as G
    from normalize.text import _LIGATURES
    for file in ("pg48149.txt", "pg49244.txt"):
        work = next(w for w in T.WORKS if w.file == file)
        root = G.read_root(os.path.join(T._SRC, file), work.note_style,
                           fixes=work.book_fixes)
        texts = [T._text(p) for p in root[0]]
        apparatus = T.text_apparatus(file, texts)
        found = {k + 1 for k, t in enumerate(texts)
                 if k not in apparatus and mostly_foreign(t.translate(_LIGATURES))}
        kept = set(T._BALMES_FP_KEPT.get(file, ()))
        assert found - kept == set(T._BALMES_FP_FOREIGN[file]) and kept <= found
        # The speakers' lines over the French letters, and Augustine's Latin.
        assert [texts[k - 1][:20] for k in T._BALMES_FP_LATIN[file]] == {
            "pg48149.txt": ["Clarke Answered:", "Leibnitz Replied:", "Clarke Answered:",
                            "Reply of Leibnitz.", "Clarke's Answer:", "Reply of Leibnitz:",
                            "Clarke's Answer:", "Reply of Leibnitz:"],
            "pg49244.txt": ['"Video igitur tempus']}[file]
    text = _text(_fp("I")) + _text(_fp("II"))
    for kept in ("In his dissertation on the Platonic philosophy he combats",
                 "Leibnitz and Clarke had a very interesting dispute on space",
                 "For the rest of this interesting discussion"):
        assert kept in text, kept
    for gone in ("Respondeo dicendum, quod ad inquirendum", "M. le chevalier Newton",
                 "Video igitur tempus", "Anni Dei æternitas", "Anni Dei aeternitas"):
        assert gone not in text, gone


# --------------------------------------------------------------------------- Hopkins


def test_hopkins_is_his_preface_and_the_poems_from_1876():
    doc = _built()["Poems of Gerard Manley Hopkins"]
    labels = _labels(doc)
    assert labels[:3] == ["Author's Preface",
                          "Poems 1876–1889 · 4. The Wreck of the Deutschland",
                          "Poems 1876–1889 · 5. Penmaen Pool"]
    for label in ("Poems 1876–1889 · 12. The Windhover",       # its title's italics run on
                  "Poems 1876–1889 · 28. At the Wedding March",  # its title the next line
                  "Poems 1876–1889 · 41. No worst, there is none",   # untitled: first line
                  "Poems 1876–1889 · 45. I wake and feel the fell of dark, not day",
                  "Poems 1876–1889 · 50. Thou art indeed just, Lord, if I contend",
                  "Unfinished Poems and Fragments · 58. St. Winefred's Well"):
        assert label in labels, label
    assert labels[-3:] == ["Unfinished Poems and Fragments · 72. Epithalamion",
                           "Unfinished Poems and Fragments · 73. Thee, God, I come from, to thee go",
                           "Unfinished Poems and Fragments · 74. To him who ever thought with love of me"]
    assert len(labels) == 70                   # the preface, 4 to 51, and 53 to 74 but 67
    # Nos. 73 and 74 from the 1918 scan (`supplement`): verse, the edition's last lines.
    assert "Towards my brother, every other\nMan my mate and counterpart." in _text(doc)
    assert "Repent he sinned and all his sins be freed." in _text(doc)
    assert (doc.year, doc.translation) == (1889, None)
    text = _text(doc)
    # Rule A: the Early Poems and Summa, before his reception; Bridges's matter.
    for gone in ("I BEAR a basket", "I HAVE desired to go", "ELECTED Silence",
                 "THE best ideal is the true", "OUR generation already is overpast",
                 "PREFACE TO NOTES", "Transcriber", "facsimile", "(*That is"):
        assert gone not in text, gone
    # The transcriber's page numbers leave; Hopkins's own enumeration stays.
    assert "to follow the example of music" in text
    assert "(1) it is the rhythm of common speech" in text and "(2) It is" in text
    # Verse keeps its lines.
    windhover = next(p for p in doc.passages if p.chapter_label.endswith("The Windhover"))
    assert "I CAUGHT this morning morning's minion, king-\ndom of daylight's" in windhover.content
    # Bridges's line numbers in the margin leave the lines; a year in a line stays.
    for gone in ("two years gone, 5", "he has flung 35", "And nursing element; 10"):
        assert gone not in text, gone
    assert "morning of\nDec. 7th. 1875" in text
    # A line opening on dots stays a line (The Woodlark).
    assert "Is known to men more than me\n… when the cry within" in text
    # A speech of St. Winefred's Well is no heading.
    marked = [p.content[m["at"]:m["end"]] for p in doc.passages
              for m in p.metadata.get("headings") or []]
    assert not [h for h in marked if h.startswith(("T. ", "W. "))]
    assert any(h.startswith("Act II.--Scene, a wood") for h in marked)
    assert "vaulty, voluminous, …\nstupendous" in text      # two spaced dots, an ellipsis


# --------------------------------------------------------------------------- Thompson


def test_thompsons_books_are_his_poems_as_their_contents_name_them():
    docs = _built()
    poems = _labels(docs["Poems"])
    assert poems[:2] == ["Dedication", "Love in Dian’s Lap · I. Before Her Portrait in Youth"]
    assert "Miscellaneous Poems · The Hound of Heaven" in poems
    assert "Miscellaneous Poems · Epilogue to A Judgment in Heaven" in poems
    assert poems[-1] == "Poems on Children · To Monica Thought Dying" and len(poems) == 21
    assert _labels(docs["Sister Songs: An Offering to Two Sisters"]) == [
        "Preface", "The Proem", "Part the First", "Part the Second", "Inscription"]
    new = _labels(docs["New Poems"])
    assert new[:2] == ["Dedication", "Sight and Insight · The Mistress of Vision"]
    assert new[-1] == "Ultima · Envoy" and len(new) == 54
    selected = docs["Selected Poems of Francis Thompson"]
    assert _labels(selected) == ["Miscellaneous Poems · " + t for t in (
        "Lines: To W.M.", 'From "The Victorian Ode"', "St Monica", "Buona Notte", "Arab Love Song",
        "The Kingdom of God")]
    # Labels as the contents print them.
    for label in ("Love in Dian’s Lap · III. Manus Animam Pinxit",
                  "Love in Dian’s Lap · IV. A Carrier-Song", "Poems on Children · To Poppy"):
        assert label in poems, label
    assert "Miscellaneous Poems · ‘Whereto art thou come’" in new
    # The preface keeps Patmore's lines as verse and its date; Lines keeps "To W.M.".
    preface = _text(docs["Sister Songs: An Offering to Two Sisters"])
    assert "“O baby Spring,\nThat flutter’st" in preface and "FRANCIS THOMPSON.\n\n1895." in preface
    assert "To W.M." in _text(selected)
    # Prose among the poems reads as paragraphs, not the transcription's lines.
    assert "while the dear friend and great Poet to whom it was addressed" in _text(docs["New Poems"])
    assert "or do you expect I shall do so soon?" in _text(selected)
    assert "from a French original—I have forgotten what." in _text(docs["New Poems"])
    text = _text(selected)
    # Correlated Greatness and A Counsel of Moderation are New Poems' (The Heart, Ultimum).
    for gone in ("BIOGRAPHICAL NOTE", "ASSUMPTA MARIA", "THE HOUND OF HEAVEN", "ENVOY",
                 "CORRELATED GREATNESS", "A COUNSEL OF MODERATION"):
        assert gone not in text, gone
    # The notes leave, counted; the verse keeps its lines.
    assert [sum(p.metadata.get("editor_note_count", 0) for p in docs[t].passages)
            for t in ("Poems", "New Poems", "Selected Poems of Francis Thompson")] == [1, 2, 3]
    hound = next(p for p in docs["Poems"].passages if p.chapter_label.endswith("Hound of Heaven"))
    assert "I FLED Him, down the nights and down the days;\nI fled Him, down the arches of the years;" in hound.content


# --------------------------------------------------------------------------- Patmore


def test_patmores_unknown_eros_and_principle_in_art():
    docs = _built()
    eros = _labels(docs["The Unknown Eros"])
    assert eros[:3] == ["Preface to the Third Edition", "Proem", "Book I · I. Saint Valentine's Day"]
    for label in ("Book I · X. The Toys", "Book I · XIV. 'If I Were Dead'",
                  "Book II · XVIII. Dead Language", "Amelia, etc. · L'Allegro"):
        assert label in eros, label
    assert eros[-1] == "Amelia, etc. · Semele" and len(eros) == 52
    assert sum(p.metadata.get("editor_note_count", 0) for p in docs["The Unknown Eros"].passages) == 3
    essays = _labels(docs["Principle in Art"])
    assert essays[:2] == ["Preface", "I. Principle in Art"]
    assert essays[-1] == "XXV. Thoughts on Knowledge, Opinion, and Inequality" and len(essays) == 26
    # A number inside an essay is a section of it, not an essay.
    styles = next(p for p in docs["Principle in Art"].passages
                  if p.chapter_label == "XXIV. Architectural Styles")
    assert ("I", 2) in [(styles.content[m["at"]:m["end"]], m.get("level"))
                        for m in styles.metadata.get("headings") or []]
    # The verse an essay quotes keeps its lines.
    assert "You must love him ere to you\nHe will seem worthy of your love," in _text(
        docs["Principle in Art"])                      # Wordsworth, in Poetical Integrity

