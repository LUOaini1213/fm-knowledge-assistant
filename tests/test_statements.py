"""Statements: whole sentences, list items and table rows with the right clause number, place, lead-in and page."""
import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pymupdf
import pytest

from fmka import demo
from fmka.parse import parse
from fmka.statements import (Row, document_statements, heading, is_printed, label_clauses, mark_is_printed, printed_lead, read_rows,
                             split_sentences)

SOURCE = json.loads(demo.SOURCES.read_text(encoding="utf-8"))[0]


@pytest.fixture(scope="module")
def fictional():
    return document_statements(SOURCE, demo.FOLDER)


def find(statements, text):
    found = [s for s in statements if text in s.text]
    assert len(found) == 1, (text, [s.text for s in found])
    return found[0]


def make(tmp_path, *pages, **source):
    """A PDF from pages of (x, y, text) pieces."""
    doc = pymupdf.open()
    for pieces in pages:
        page = doc.new_page()
        for x, y, text in pieces:
            page.insert_text((x, y), text, fontsize=10)
    doc.save(tmp_path / "code.pdf")
    return {"id": "code", "file": "code.pdf", "numbered": True, "title": "Code", **source}


# ---------- sentences ----------
def test_sentences_keep_the_page_they_start_on():
    parts = [("Doors shall be 900 mm wide. A door in a", 4), ("corridor may be narrower. See Cl. 2.3 for exits.", 5)]
    assert split_sentences(parts) == [("Doors shall be 900 mm wide.", 4), ("A door in a corridor may be narrower.", 4),
                                      ("See Cl. 2.3 for exits.", 5)]


def test_abbreviations_and_leading_numbers_do_not_end_a_sentence():
    assert [s for s, _ in split_sentences([("1.2. Adaptive Pricing", 1)])] == ["1.2. Adaptive Pricing"]
    assert [s for s, _ in split_sentences([("Use tiles (e.g. Granite) of min. Class 2, etc. They last.", 1)])] == [
        "Use tiles (e.g. Granite) of min. Class 2, etc. They last."]
    assert len(split_sentences([("It is 5 m. The next is 6 m.", 1)])) == 2


def test_a_word_broken_at_its_hyphen_is_joined_again():
    assert split_sentences([("Floors shall be non-", 1), ("slip. Doors - when", 1), ("shut - are safe.", 1)]) == [
        ("Floors shall be non-slip.", 1), ("Doors - when shut - are safe.", 1)]


# ---------- clause numbers ----------
def row(text, **more):
    return Row(1, text.split(" | "), 0, 100, [], **more)


def clauses(*texts):
    rows = [row(t) for t in texts]
    label_clauses(rows, numbered=True)
    return [r.clause for r in rows]


def titles(*texts):
    return label_clauses([row(t) for t in texts], numbered=True)


def test_only_the_next_number_in_order_starts_a_clause():
    assert clauses("2.1 General", "2.2 Doors", "4.2B and Table 4.2C.", "5.0 N and have marks", "2.2.1 Width",
                   "2.2.7 of this code applies", "2.2.2 Height") == ["2.1", "2.2", "2.2", "2.2", "2.2.1", "2.2.1", "2.2.2"]


def test_a_gap_is_accepted_only_in_front_of_a_title():
    assert clauses("2.1 General", "2.4 Exits", "2.9 mm of paint") == ["2.1", "2.4", "2.4"]


def test_annex_and_chapter_start_their_own_part():
    assert clauses("2.1 General", "ANNEX 3A : TESTS", "Walls are tested.", "3.1 Walls", "CHAPTER 4 LIFTS", "Lifts are safe.",
                   "4.1 Cars") == ["2.1", "Annex 3A", "Annex 3A", "3.1", "", "", "4.1"]


def test_a_line_of_a_checklist_is_not_a_chapter():
    """The Fire Code prints a checklist with a line "10 Clear of obstruction" in front of its chapter 10."""
    before = ["1.1 General", "Walls are tested.", "ANNEX 1A : CHECKS", "1 | Blank cap provided"]
    after = ["2.1 Gas", "Gas is stored outside."]
    assert "2" not in titles(*before, "2 | Clear of obstruction", "4 | Wet mains", *after)
    assert "2" not in titles(*before, "2 | Clear of obstruction", "3 | Mains pipes", *after)
    assert titles("1.1 General", "2 | Special installations", *after)["2"] == "Special installations"
    assert "2" not in titles("1.1 General", "2 | Clear of obstruction", "1.2 Doors")


# ---------- the fictional code ----------
def test_a_sentence_keeps_clause_heading_and_page(fictional):
    s = find(fictional, "entrance door of a site office shall be not less than 950 mm")
    assert (s.clause, s.path, s.page, s.kind) == ("2.2.1", "", 3, "sentence")
    assert s.heading == "2 SITE OFFICES > 2.2 ACCESS > 2.2.1 Entrance door"


def test_the_page_is_that_of_the_sentence_not_of_the_clause_title(fictional):
    title = [s for s in fictional if s.clause == "2.3.2" and s.text == "Fresh air"]
    assert title[0].page == 3 and find(fictional, "6% of the floor area").page == 4


def test_list_items_keep_marker_place_and_introduction(fictional):
    s = find(fictional, "have a clear width of at least 900 mm.")
    assert (s.clause, s.path, s.mark) == ("3.1.2", "c.(2)", "(2)")
    assert json.loads(s.lead)[-2:] == [["c.", "Outside stairs"],
                                       ["", "Each upper storey shall have two outside stairs, which shall:"]]
    after = find(fictional, "Welding and cutting")  # the list does not swallow the next clause
    assert (after.clause, after.path) == ("3.1.3", "")


def test_table_rows_keep_cells_caption_and_header(fictional):
    s = find(fictional, "21 - 60")
    assert (s.kind, s.text, s.table, s.clause) == ("row", "21 - 60 | 2 | 25 m", "Table 2.2A", "2.2")
    assert [words for _, words in json.loads(s.lead)][-2:] == [
        "TABLE 2.2A : EXITS OF SITE OFFICES", "People in the office | Number of exits | Travel distance"]


def test_a_table_without_numbers_and_lines_is_not_lost_but_never_quoted(tmp_path):
    """Read by height alone it cannot be told from words in a drawing. It still stands in "the whole clause"."""
    source = make(tmp_path, [(60, 60, "1.1 Keys"), (60, 80, "Room"), (200, 80, "Key holder"), (60, 100, "Store"), (200, 100, "Site manager")])
    rows = [s for s in document_statements(source, tmp_path) if s.kind == "label"]
    assert [s.text for s in rows] == ["Room | Key holder", "Store | Site manager"] and json.loads(rows[1].lead) == [["", "Room | Key holder"]]


def test_text_from_before_an_amendment_is_never_a_statement(fictional):
    pages = [p.get_text() for p in pymupdf.open(demo.PDF)]
    assert any("not less than 800 mm" in p for p in pages)  # it is printed in the amendment table
    assert not any("800 mm" in s.text or "1.8 m high" in s.text for s in fictional)


def test_every_statement_is_printed_on_its_page(fictional):
    assert all(s.printed for s in fictional)
    pages = [re.sub(r"\s", "", p.get_text()) for p in pymupdf.open(demo.PDF)]
    for s in fictional:
        for piece in s.text.split(" | "):
            assert re.sub(r"\s", "", piece) in pages[s.page - 1] + (pages[s.page] if s.page < len(pages) else ""), s.text


def test_skipped_pages_are_not_read(fictional):
    assert min(s.page for s in fictional) == 2  # page 1 is the title page


def test_words_that_the_page_prints_elsewhere_are_marked(tmp_path):
    """The two pieces stand side by side but belong to different text; read as one line they form a new sentence."""
    source = make(tmp_path, [(60, 60, "1.1 Doors"), (130, 80, "at least 900 mm wide."), (60, 80, "The hall door is")])
    s = document_statements(source, tmp_path)[-1]
    assert (s.text, s.printed) == ("The hall door is at least 900 mm wide.", False)


def test_words_in_another_order_are_not_word_for_word():
    pages = ["Thestairis900mmwide.Itstandsatthe", "northsideofthehall."]
    assert is_printed("The stair is 900 mm wide.", 1, pages) and is_printed("It stands at the north side of the hall.", 1, pages)
    assert not is_printed("The stair is wide.", 1, pages) and not is_printed("The stair is 900 mm wide.", 2, pages)
    assert is_printed("The stair | 900 mm | 2 | -", 1, pages) and not is_printed("The stair | 800 mm", 1, pages)


def test_the_committed_pdf_is_drawn_from_the_committed_text(tmp_path):
    demo.draw(tmp_path / "again.pdf")
    old, new = ([p.get_text() for p in pymupdf.open(path)] for path in (demo.PDF, tmp_path / "again.pdf"))
    assert old == new and all(demo.BANNER in page for page in old)


def test_search_chunks_and_statements_count_lines_alike(fictional):
    """A chunk found by the search leads to the statements of its clause through the line numbers."""
    chunks = parse(SOURCE, demo.FOLDER)
    door = next(c for c in chunks if c.clause == "4.1.3")
    linked = [s for s in fictional if s.line_from < door.line_to and s.line_to > door.line_from]
    assert {s.clause for s in linked} == {"4.1.3"} and any("4.5 m wide" in s.text for s in linked)


# ---------- layouts that only the real documents have ----------
def test_a_marker_that_repeats_on_many_pages_stays_with_its_item(tmp_path):
    names = "Halls Rooms Lobbies Stores Offices".split()
    pages = [[(60, 60, f"{n}.1 {name}"), (60, 75, f"This part is about {name}."), (60, 90, "Doors must:"), (60, 110, "(a)"),
              (90, 110, f"be {n}00 mm wide."), (60, 130, f"{name} are large."), (60, 150, f"{name} are safe.")]
             for n, name in enumerate(names, start=1)]
    statements = document_statements(make(tmp_path, *pages), tmp_path)
    assert [(s.clause, s.path) for s in statements if "mm wide" in s.text] == [(f"{n}.1", "(a)") for n in range(1, 6)]


def test_unnumbered_documents_are_split_by_page(tmp_path):
    source = make(tmp_path, [(60, 60, "Checks are done as follows:"), (60, 80, "i) look at every beam in the building;")],
                  [(60, 60, "ii) measure all cracks that are found.")], numbered=False)
    first, second = [s for s in document_statements(source, tmp_path) if s.mark]
    assert (first.clause, first.page, json.loads(first.lead)) == ("", 1, [["", "Checks are done as follows:"]])
    assert (second.page, json.loads(second.lead)) == (2, [])  # no words carried over from another page


def test_i_after_h_is_a_letter_and_not_a_new_list(tmp_path):
    words = "sand lime clay loam peat silt rock turf soil".split()
    source = make(tmp_path, [(60, 60, "1.1 Fill"), *((60, 80 + 14 * n, f"({chr(97 + n)}) Fill of {word} is allowed.") for n, word in enumerate(words)),
                             (80, 220, "(i) if it is dry; or"), (80, 234, "(ii) if it is clean.")])
    statements = document_statements(source, tmp_path)
    assert [find(statements, w).path for w in ("rock", "turf", "soil", "dry", "clean")] == ["(g)", "(h)", "(i)", "(i)(i)", "(i)(ii)"]


@pytest.mark.parametrize("item, path", [
    ("Bins shall be washed.", ""),       # a sentence: the line below its marker is a paragraph of the clause
    ("Washing of bins", "(b)")])         # a heading: the line below it is its text
def test_a_paragraph_below_the_marker_ends_a_list_item_unless_the_item_is_a_heading(tmp_path, item, path):
    """The environmental health code ends a list about bin centres with a paragraph about bin points."""
    source = make(tmp_path, [(60, 60, "1.1 Bins"), (60, 80, "A bin centre must have:"), (60, 100, "(a)"), (90, 100, "a roof over all bins; and"),
                             (60, 120, "(b)"), (90, 120, item), (60, 140, "Where a bin point is provided, taps are not required."),
                             (60, 160, "(c)"), (90, 160, "Doors are shut.")])
    s = find(document_statements(source, tmp_path), "bin point")
    assert (s.clause, s.path) == ("1.1", path) and (s.lead == "[]") == (path == "")
    assert find(document_statements(source, tmp_path), "Doors are shut").path == "(c)"  # the list goes on


def test_a_sentence_that_goes_on_below_its_marker_stays_in_its_item(tmp_path):
    source = make(tmp_path, [(60, 60, "1.1 Bins"), (60, 100, "(a)"), (90, 100, "The bins of every flat in the block shall be washed with"),
                             (60, 114, "water that is hot.")])
    assert find(document_statements(source, tmp_path), "hot").text == (
        "The bins of every flat in the block shall be washed with water that is hot.")


def test_a_marker_is_recorded_as_printed_only_in_front_of_its_own_words(tmp_path):
    source = make(tmp_path, [(60, 60, "1.1 Bins"), (60, 100, "(a)"), (90, 100, "Bins are washed. They are dried.")])
    first, second = [s for s in document_statements(source, tmp_path) if s.mark or "dried" in s.text]
    assert (first.text, first.mark_printed) == ("Bins are washed.", True) and not second.mark_printed
    page = "(a)Binsarewashed.(b)Theyaredried."
    assert mark_is_printed("(a)", "Bins are washed.", page) and not mark_is_printed("(b)", "Bins are washed.", page)


def test_a_lead_in_has_only_printed_words():
    pages = ["1.1Bins(a)Generalrulesforbins:", "(1)washthem"]
    lead = [["(a)", "General rules for bins:"], ["(a)", "rules for bins:"], ["", "General bins"], ["", "wash | them"]]
    assert printed_lead(lead, 1, 1, pages, pages) == [["(a)", "General rules for bins:"], ["(a) …", "rules for bins:"], ["", "wash | them"]]
    assert printed_lead([["", "wash them"]], 1, 1, pages[:1] + ["", "washthem"], pages[:1] + ["", "washthem"]) == []  # a later page


def test_a_sentence_that_starts_with_it_or_this_keeps_the_sentence_before(tmp_path):
    source = make(tmp_path, [(60, 60, "1.1 Water"), (60, 80, "One tap is needed for 40 persons. It shall be within 50 m of the hall.")])
    s = find(document_statements(source, tmp_path), "within 50 m")
    assert json.loads(s.lead)[-1] == ["", "One tap is needed for 40 persons."]


def test_a_table_of_contents_is_never_quoted(tmp_path):
    dots = " " + "." * 40 + " "
    source = make(tmp_path, [(60, 60 + 20 * n, f"{name}{dots}{n + 2}") for n, name in enumerate(("Doors", "Walls", "Annex A Tests"))],
                  [(60, 60, "Doors are safe.")], numbered=False)
    assert [s.text for s in document_statements(source, tmp_path)] == ["Doors are safe."]


def test_a_list_marker_left_of_an_open_list_closes_it(tmp_path):
    """The Fire Code prints a stray "(6)" before "a."; the items of a. must not become part of it."""
    source = make(tmp_path, [(60, 60, "1.1 Wards"), (90, 80, "(6) Provision of lifts"), (75, 100, "a. General"),
                             (90, 120, "(1) Wards shall have two exits.")])
    assert [s.path for s in document_statements(source, tmp_path) if "two exits" in s.text] == ["a.(1)"]


def test_a_note_beside_its_text_is_not_a_table(tmp_path):
    source = make(tmp_path, [(60, 60, "1.1 Ramps"), (60, 80, "Note 1"), (140, 80, "Ramps of 1:25 need no handrail.")])
    note = document_statements(source, tmp_path)[-1]
    assert (note.kind, note.text) == ("sentence", "Note 1 Ramps of 1:25 need no handrail.")


def test_a_label_beside_a_paragraph_is_not_mixed_into_it(tmp_path):
    """The label stands at half height between the two lines of the text beside it."""
    source = make(tmp_path, [(60, 60, "1.1 Heat"), (200, 80, "Heat shall be taken back from exhaust air where"), (60, 88, "Heat recovery"),
                             (200, 96, "the supply air is heated.")])
    texts = [s.text for s in document_statements(source, tmp_path)]
    assert "Heat shall be taken back from exhaust air where the supply air is heated." in texts and "Heat recovery" in texts


def test_running_headers_and_page_numbers_are_not_rows(tmp_path):
    words = "Doors Walls Stairs Ramps Lifts Roofs".split()
    source = make(tmp_path, *[[(60, 40, "CODE OF BUILDINGS"), (60, 80, f"{n}.1 {word} are safe."), (60, 100, f"{word} are clean."),
                               (60, 120, f"{word} are light."), (300, 800, str(n)), (60, 815, f"PART {n}")]
                              for n, word in enumerate(words, start=1)])
    text = [r.text for r in read_rows(tmp_path / source["file"])]
    assert text == [t for n, w in enumerate(words, 1) for t in (f"{n}.1 {w} are safe.", f"{w} are clean.", f"{w} are light.")]


def places(statements):
    return {s.text: s.path for s in statements}


def test_a_list_goes_on_after_a_note_that_stands_further_to_the_left(tmp_path):
    """Fire Code 7.4.5: "Note:" stands left of c.(2)(a). The next item was cited as 7.4.5(b), and d. as 7.4.5(c)(ii)d."""
    source = make(tmp_path, [(60, 60, "1.1 Smoke"), (75, 80, "a. Size"), (90, 100, "(1) Halls"), (105, 120, "(a) Halls shall be dry."), (60, 140, "Note:"),
                             (60, 160, "Fire grows fast."), (105, 180, "(b) Rooms shall be light."), (90, 200, "(2) Lofts shall be warm."), (75, 220, "b. Air shall be clean.")])
    found = places(document_statements(source, tmp_path))
    assert [found[t] for t in ("Halls shall be dry.", "Fire grows fast.", "Rooms shall be light.", "Lofts shall be warm.", "Air shall be clean.")] == [
        "a.(1)(a)", "", "a.(1)(b)", "a.(2)", "b."]


def test_numbers_that_start_again_at_the_same_place_are_a_new_list(tmp_path):
    """Annex 3A of the Fire Code: "10. Cavity wall" ends one table, "1. Steel frame" starts the next. It is not item 10.1."""
    source = make(tmp_path, [(60, 60, "1.1 Walls"), (60, 80, "1. Brick walls are thick."), (60, 100, "2. Clay walls are light."), (60, 120, "1. Steel frames are thin.")])
    assert places(document_statements(source, tmp_path))["Steel frames are thin."] == "1."


def test_i_further_to_the_right_than_h_is_the_first_item_inside_h(tmp_path):
    words = "sand lime clay loam peat silt rock turf".split()
    source = make(tmp_path, [(60, 60, "1.1 Fill"), *((60, 80 + 14 * n, f"({chr(97 + n)}) Fill of {word} is allowed:") for n, word in enumerate(words)),
                             (85, 200, "(i) if it is dry; and"), (85, 214, "(ii) if it is clean."), (60, 230, "(i) Fill of soil is banned."), (60, 244, "(j) Fill of ash is banned.")])
    found = places(document_statements(source, tmp_path))
    assert [found[t] for t in ("if it is dry; and", "if it is clean.", "Fill of soil is banned.", "Fill of ash is banned.")] == ["(h)(i)", "(h)(ii)", "(i)", "(j)"]


def test_a_marker_that_fits_no_open_list_stands_beside_the_items_at_its_height(tmp_path):
    """Fire Code 9.2.2 prints "(b)" where "b." is meant. It is no part of item a.(2)."""
    source = make(tmp_path, [(60, 60, "1.1 Lifts"), (75, 80, "a. Floors"), (100, 100, "(1) Floors are dry."), (75, 120, "(b) Lifts are fast.")])
    assert places(document_statements(source, tmp_path))["Lifts are fast."] == "(b)"


def test_advice_is_not_read_as_a_part_of_the_list_above_it(tmp_path):
    """Accessibility Code 4.4.10: 22 N is advice for sliding doors. It stood under "swing doors must not be more than:"."""
    source = make(tmp_path, [(60, 60, "1.1 Force"), (60, 80, "The force to open swing doors must be at most:"), (90, 100, "(a) 30 N at the start; and"),
                             (90, 120, "(b) 20 N at the end."), (300, 150, "Advisory to clause 1.1"), (70, 170, "- Sliding doors should need 22 N."),
                             (70, 190, "- Closers should be strong. This keeps doors shut.")])
    found = {s.text: json.loads(s.lead) for s in document_statements(source, tmp_path)}
    assert found["20 N at the end."] == [["", "The force to open swing doors must be at most:"]]
    assert found["Sliding doors should need 22 N."] == found["Closers should be strong."] == [["", "Advisory to clause 1.1"]]
    assert found["This keeps doors shut."][0] == ["", "Advisory to clause 1.1"] and found["Advisory to clause 1.1"] == []


def test_a_list_inside_advice_keeps_the_title_of_the_advice(tmp_path):
    source = make(tmp_path, [(60, 60, "1.1 Force"), (60, 80, "Doors must be light."), (300, 110, "Advisory to clause 1.1"), (70, 130, "Heavy doors should have:"),
                             (70, 150, "- A strong closer; and"), (70, 170, "- A wide handle.")])
    found = {s.text: json.loads(s.lead) for s in document_statements(source, tmp_path)}
    assert found["A wide handle."] == [["", "Advisory to clause 1.1"], ["", "Heavy doors should have:"]]
    assert ["", "Advisory to clause 1.1"] not in found["Doors must be light."]


def test_bullets_that_are_dashes_are_items_of_their_own(tmp_path):
    source = make(tmp_path, [(60, 60, "Poor examples:"), (60, 80, "- \"No faults at all\" is out of reach."), (60, 100, "- Repairs in 1 day are rarely needed."),
                             (60, 120, "The pump is on - off again.")], numbered=False)
    found = document_statements(source, tmp_path)
    leads = {s.text: (s.mark, s.path, s.lead) for s in found}
    assert leads["Repairs in 1 day are rarely needed."] == ("-", "", '[["", "Poor examples:"]]')
    assert "The pump is on - off again." in leads


def test_a_table_of_a_whole_chapter_belongs_to_no_clause_and_no_list_item(tmp_path):
    source = make(tmp_path, [(60, 40, "CHAPTER 1 PRODUCTS"), (60, 60, "1.1 Tests"), (75, 80, "a. Doors are tested once."), (75, 100, "TABLE 1A PRODUCTS"), (75, 120, "Door"), (300, 120, "2 h"),
                             (75, 140, "Wall"), (300, 140, "4 h")])
    found = [s for s in document_statements(source, tmp_path) if s.kind == "row"]
    assert {(s.clause, s.table, s.path, s.heading, s.lead) for s in found} == {("", "Table 1A", "", "1 PRODUCTS", '[["", "TABLE 1A PRODUCTS"]]')}


# ---------- eval/check_statements.py ----------
def test_printed_cross_references_are_compared_with_the_places_that_were_read():
    path = Path(__file__).resolve().parents[1] / "eval" / "check_statements.py"
    spec = importlib.util.spec_from_file_location("check_statements", path)
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    read = [SimpleNamespace(clause=clause, path=place, table="", text=text) for clause, place, text in (
        ("2.2.13", "b.(7)(c)", "Doors shall be shut."), ("3.1", "", "See Cl.2.2.13b.(7)(c) and Cl. 2.2.13b.(8)."),
        ("3.2", "", "Cl.2.2.13b.(7)(c) applies. Cl.4.1 has no part to compare."))]
    assert check.compare(read, check.PRINTED["firecode2023"]) == {"references": 2, "found": 1, "missing": ["2.2.13 b8"]}
    for place, wrong in (("b.(7)(c)", False), ("(h)(i)", False), ("(i)(ii)", False), ("(j)i.", False), ("f.(l)(b)", True), ("d.(ii)(b)(a)", True), ("(1)(2)", True), ("", False)):
        assert check.impossible(place) == wrong, place
    shown = [SimpleNamespace(heading=h) for h in ("1 Doors & walls > 1.1 General", "1 Doors & walls", "2 Clear of obstruction > 2.1 Gas", "Annex 1A")]
    assert check.compare_chapters(shown, {"1": "Doors &  Walls", "2": "Special installations", "3": "Lifts"}) == {
        "chapters": 3, "same_title": 1, "different": ["2", "3"]}


# ---------- titles in documents that are cited by page ----------
def pages_of(tmp_path, *pages):
    """A guide without clause numbers from pages of (y, words, size): letters larger than 10 are a title."""
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page()
        for y, words, size in lines:
            page.insert_text((60, y), words, fontsize=size)
    doc.save(tmp_path / "code.pdf")
    return document_statements({"id": "code", "file": "code.pdf", "numbered": False, "title": "Guide"}, tmp_path)


BODY = [(y, "Some more words of ordinary text stand here, so that this is the usual size.", 10) for y in (600, 640, 680)]


def test_printed_section_titles_are_the_heading_of_the_sentences_below_them(tmp_path):
    found = pages_of(tmp_path, [(60, "1 Drains", 14), (90, "1.1 Reduce the risk of choked condensate drain pipes in rooms", 13),
                                (106, "with cooling units", 13), (130, "Pipes shall fall at least 1:100.", 10),
                                (150, "1.2 Litres are lost every day.", 10), (170, "Traps shall be deep.", 10)] + BODY,
                     [(60, "Covers shall be tight.", 10), (90, "1.2 Covers", 13), (110, "Lids shall be light.", 10)] + BODY)
    heading = {s.text: s.heading for s in found}
    first = "1 Drains > 1.1 Reduce the risk of choked condensate drain pipes in rooms with cooling units"
    assert heading["Pipes shall fall at least 1:100."] == heading["Traps shall be deep."] == first
    assert heading["Covers shall be tight."] == first, "a section goes on over the page"
    assert heading["Lids shall be light."] == "1 Drains > 1.2 Covers" and all(s.clause == "" for s in found)
    assert find(found, "Lids").page == 2 and find(found, "Pipes shall").line_to < find(found, "Lids").line_from


def test_a_larger_title_without_a_number_ends_the_section_above_it(tmp_path):
    """Otherwise the annex of a guide would be cited as its last section."""
    found = pages_of(tmp_path, [(60, "1 Drains", 13), (90, "Pipes shall fall at least 1:100.", 10), (120, "Requirement Tables", 16),
                                (150, "Hotels need two pipes.", 10), (180, "SECTION 2 - PUMPS", 13), (205, "Pumps shall be dry.", 10), (230, "1 Noise", 13), (260, "Pumps shall be quiet.", 10),
                                (290, "Figure 4 Typical pump", 16), (320, "Fans shall be quiet.", 10)] + BODY,
                     [(60 + 60 * n, words, size) for n, (words, size) in enumerate(
                         [("Assessment (1 point)", 16), ("One point is given.", 10), ("Assessment (2 points)", 16), ("Two points are given.", 10),
                          ("Assessment (3 points)", 16), ("Three points are given.", 10)])] + BODY)
    heading = {s.text: s.heading for s in found}
    assert heading["Pipes shall fall at least 1:100."] == "1 Drains" and heading["Hotels need two pipes."] == "Requirement Tables"
    assert heading["Pumps shall be dry."] == "SECTION 2 - PUMPS"
    assert heading["Pumps shall be quiet."] == heading["Fans shall be quiet."] == "1 Noise", "a new chapter starts to count again"
    assert heading["Two points are given."] == "1 Noise", "a title that comes back in many sections is no section"


def test_a_question_is_the_title_of_its_answer_also_on_the_next_page(tmp_path):
    found = pages_of(tmp_path, [(60, "Q1 I own a flat. Can I ask", 10), (76, "my own engineer?", 10), (100, "A1 No.", 10)] + BODY,
                     [(60, "All owners appoint one engineer.", 10), (90, "Q2 Who pays?", 10), (110, "A2 The owners pay.", 10),
                      (130, "Q3 When?", 10), (150, "A3 Every year.", 10)] + BODY)
    heading = {s.text: s.heading for s in found}
    assert heading["All owners appoint one engineer."] == "Q1 I own a flat. Can I ask my own engineer?"
    assert heading["A2 The owners pay."] == "Q2 Who pays?" and heading["A3 Every year."] == "Q3 When?"


def test_a_label_in_a_drawing_is_no_question(tmp_path):
    found = pages_of(tmp_path, [(60, "Q2 pump", 10), (100, "Pumps shall be quiet.", 10)] + BODY)
    assert find(found, "Pumps").heading == ""


def test_a_worked_example_goes_on_to_the_next_section_title_also_over_the_page(tmp_path):
    found = pages_of(tmp_path, [(60, "1 Lamps", 13), (90, "Offices need 5 W.", 10), (120, "Worked Example 2a:", 10), (150, "One office has 12 W.", 10)] + BODY,
                     [(60, "It has 450 lamps.", 10), (90, "2 Fans", 13), (120, "Fans need 3 W.", 10)] + BODY)
    example = {s.text: [words for _, words in json.loads(s.lead)][:1] == ["Worked Example 2a:"] for s in found}
    assert example["One office has 12 W."] and example["It has 450 lamps."]
    assert not example["Offices need 5 W."] and not example["Fans need 3 W."] and not example["Worked Example 2a:"]


# ---------- annexes ----------
def test_an_annex_counts_its_own_sections(tmp_path):
    rows = [row("2.1 General"), row("2.2 Siting"), row("APPENDIX 02 - Manual"), row("1.0 General", bold=True), row("Keep it."),
            row("4.1 Evacuation", bold=True), row("4.3 metres of hose"), row("3.1 Next")]
    found = label_clauses(rows, numbered=True)
    assert [r.clause for r in rows] == ["2.1", "2.2", "Appendix 02", "Appendix 02, 1.0", "Appendix 02, 1.0", "Appendix 02, 4.1",
                                        "Appendix 02, 4.1", "3.1"]
    assert heading("Appendix 02, 4.1", found) == "Appendix 02 Manual > 4.1 Evacuation" and heading("Appendix 02", found) == "Appendix 02 Manual"


def test_an_annex_whose_title_stands_only_in_the_contents_is_named_in_the_source_list():
    rows = [row("2.1 General"), row("Keep it."), Row(2, ["Hand it over."], 0, 100, []), Row(3, ["Read it."], 0, 100, [])]
    titles_found = label_clauses(rows, True, {"2": "APPENDIX 02 - Manual"})
    assert [r.clause for r in rows] == ["2.1", "2.1", "Appendix 02", "Appendix 02"] and titles_found["Appendix 02"] == "Manual"


def test_a_dash_introduces_a_list_as_a_colon_does(tmp_path):
    found = document_statements(make(tmp_path, [(60, 80, "1.1 Boats"), (60, 100, "A floating structure is a structure that -"),
                                                (75, 120, "i."), (95, 120, "is supported by water;"), (75, 140, "ii."), (95, 140, "is moored.")]), tmp_path)
    assert json.loads(find(found, "is moored.").lead) == [["", "A floating structure is a structure that -"]]


def test_words_side_by_side_without_a_number_are_labels_unless_they_stand_in_a_table(tmp_path):
    found = document_statements(make(tmp_path, [(60, 80, "1.1 Signs"), (60, 100, "Driveway"), (300, 100, "Kerb ramp"), (60, 120, "Slope 5 mm"), (300, 120, "Flat"),
                                                (60, 160, "TABLE 1.1A COLOURS"), (60, 180, "Exit"), (300, 180, "Green")]), tmp_path)
    assert {s.text: s.kind for s in found if " | " in s.text} == {"Driveway | Kerb ramp": "label", "Slope 5 mm | Flat": "row", "Exit | Green": "row"}
