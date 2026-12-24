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
from fmka.statements import (document_statements, is_printed, label_clauses, mark_is_printed, printed_lead, read_rows,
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
class FakeRow:
    def __init__(self, text):
        self.cells, self.text, self.starts_clause, self.clause = text.split(" | "), text.replace(" | ", " "), False, ""


def clauses(*texts):
    rows = [FakeRow(t) for t in texts]
    label_clauses(rows, numbered=True)
    return [r.clause for r in rows]


def titles(*texts):
    return label_clauses([FakeRow(t) for t in texts], numbered=True)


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


def test_a_table_without_numbers_is_not_lost(tmp_path):
    source = make(tmp_path, [(60, 60, "1.1 Keys"), (60, 80, "Room"), (200, 80, "Key holder"), (60, 100, "Store"), (200, 100, "Site manager")])
    rows = [s for s in document_statements(source, tmp_path) if s.kind == "row"]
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
    shown = [SimpleNamespace(heading=h) for h in ("1 Doors & walls > 1.1 General", "1 Doors & walls", "2 Clear of obstruction > 2.1 Gas", "Annex 1A")]
    assert check.compare_chapters(shown, {"1": "Doors &  Walls", "2": "Special installations", "3": "Lifts"}) == {
        "chapters": 3, "same_title": 1, "different": ["2", "3"]}
