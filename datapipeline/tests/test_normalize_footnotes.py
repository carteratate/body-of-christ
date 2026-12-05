from normalize.footnotes import strip_footnote_markers, strip_note_callers


def test_strips_inline_endnote_anchors():
    assert strip_footnote_markers("on the condition of the working classes.[1] It is") \
        == "on the condition of the working classes. It is"


def test_strips_after_quote():
    assert strip_footnote_markers('became poor”;[18] and who') == 'became poor”; and who'


def test_leaves_text_without_markers():
    assert strip_footnote_markers("no markers here") == "no markers here"


def test_a_citation_number_after_n_dot_is_no_caller():
    assert strip_note_callers('contained in n.11 for those who are "impeded."') == \
        'contained in n.11 for those who are "impeded."'


def test_a_caller_parting_two_words_leaves_a_space():
    assert strip_note_callers("on the Liturgy(4)and have") == "on the Liturgy and have"
    assert strip_note_callers("God.(3) This") == "God. This"


def test_without_paren_callers_a_parenthesised_number_is_text():
    assert strip_note_callers("the Edict of Milan (313), issued", parens=False) == \
        "the Edict of Milan (313), issued"


def test_a_caller_after_a_straight_closing_quote():
    assert strip_note_callers("not a nation.'(2)") == "not a nation.'"
    assert strip_note_callers("the 'bread of angels' (77) that") == "the 'bread of angels' that"
