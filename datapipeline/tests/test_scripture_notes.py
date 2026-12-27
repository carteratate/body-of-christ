import pytest

from ingest.scripture_notes import scripture_reference


@pytest.mark.parametrize("note, ref", [
    ("Matt. xxiv. 15.", "Matt. xxiv. 15."),
    ("2 Kings xx. 7; Isa. xxxviii. 21.", "2 Kings xx. 7; Isa. xxxviii. 21."),
    ("Ex. xx. 12, 13.", "Ex. xx. 12, 13."),
    ("Ps. xliii. 20 (LXX.).", "Ps. xliii. 20 (LXX.)."),
    ("Job xx. 18, LXX.; Prov. xi. 4.", "Job xx. 18, LXX.; Prov. xi. 4."),
    ("Cf. Ex. xx. 12 and Eph. vi. 2, 3.", "Cf. Ex. xx. 12 and Eph. vi. 2, 3."),
    ("[Isa. xxxiii. 17.]", "Isa. xxxiii. 17."),
    # A reference followed by an editor's remark keeps the reference only.
    ("Ps. xxxiv. 8, where Clem. has read Χριστός for χρηστός.", "Ps. xxxiv. 8."),
    ("Matt. xviii. 7. [See R.V.]", "Matt. xviii. 7."),
    ("Heb. x. 25. Barnabas (cap. iv.) reproves the same fault.", "Heb. x. 25."),
    # Sol review, 1.10b: Arabic chapter and verse; a numbered book after a verse list;
    # a colon opening the remark.
    ("Luke 17:21.", "Luke 17:21."),
    ("Comp. 1 Cor. iii. 16, 1 Cor. vi. 19.", "Comp. 1 Cor. iii. 16, 1 Cor. vi. 19."),
    ("Gen. xxxii. 28: Israel = a prince of God.", "Gen. xxxii. 28."),
])
def test_scripture_references_are_kept(note, ref):
    assert scripture_reference(note) == ref


@pytest.mark.parametrize("note", [
    "Literally, “bidding farewell to.”",
    "[A noble utterance from Christian philosophy.]",
    "ἐγγαστριμύθοις.",
    "The ms. has, “and.”",
    "See this series, vol. iii. Elucid. II. p. 630.",
    "Virg., Georg., iii. 112, 102.",
    "Hist. of Susannah 1–3.",
    "In Heb. the word is plural.",
    "A city of Tripolis.",
])
def test_other_notes_are_not(note):
    assert scripture_reference(note) is None


# Editions' own forms (5.6b), read on the edition path only: Gibbons's dotted Roman book
# number, the Douay names, and a further reference after ", and"; the Gutenberg texts'
# Vulgate names ("Joan.", "Isai.", "Psal."); Eales's "S. Luke"; Webb's "Jerem." and "Cp.".
@pytest.mark.parametrize("note, ref", [
    ("II. Cor. iv. 17.", "II. Cor. iv. 17."),
    ("IV. Kings v.", "IV. Kings v."),
    ("II. Paralip. vii. 15.", "II. Paralip. vii. 15."),
    ("Josue xvii. 1.", "Josue xvii. 1."),
    ("I. Cor. x. 16, and xi. 23-29.", "I. Cor. x. 16, and xi. 23-29."),
    ("Joan. xix. 26.", "Joan. xix. 26."),
    ("Gal. i, 10; Eph. vi, 5, 6.", "Gal. i, 10; Eph. vi, 5, 6."),
    ("Isai. xli. 25: Jer. i. 14.", "Isai. xli. 25: Jer. i. 14."),
    ("Psal. l. 19.", "Psal. l. 19."),
    ("S. Luke xxi. 2–4.", "S. Luke xxi. 2–4."),
    ("Jerem. iii. 1.", "Jerem. iii. 1."),
    ("Cp. 1 Cor. ix. 7.", "Cp. 1 Cor. ix. 7."),
    ("Cp. Prov. xx. 9.", "Cp. Prov. xx. 9."),
])
def test_douay_forms_on_the_edition_path(note, ref):
    assert scripture_reference(note, vulgate=True) == ref
    assert scripture_reference(note) != ref


# A sermon, and St Bridget's Revelations cited by book and chapter, which is no Apocalypse.
@pytest.mark.parametrize("note", [
    "Serm. 18, de Sanct.", "Rev. l. 4, c. 53.", "Rev. l. 1. c. 46."])
def test_other_works_are_no_scripture_on_the_edition_path(note):
    assert scripture_reference(note, vulgate=True) is None
