"""Tables that are drawn with lines: cells of several lines, headers of several rows, labels beside several rows."""
import json

import pymupdf
import pytest

from fmka.statements import document_statements
from fmka.tables import left_out, read_table


def drawn(tmp_path, *pages, numbered=True):
    """A PDF from pages of (texts, lines): texts are (x, y, words), lines are (x0, y0, x1, y1)."""
    doc = pymupdf.open()
    for texts, lines in pages:
        page = doc.new_page()
        for x, y, words in texts:
            page.insert_text((x, y), words, fontsize=10)
        for x0, y0, x1, y1 in lines:
            page.draw_line((x0, y0), (x1, y1))
    doc.save(tmp_path / "code.pdf")
    return document_statements({"id": "code", "file": "code.pdf", "numbered": numbered, "title": "Code"}, tmp_path)


def grid(xs, ys):
    return [(x, ys[0], x, ys[-1]) for x in xs] + [(xs[0], y, xs[-1], y) for y in ys]


def rows(statements):
    return [(s.text, json.loads(s.lead)[-1][1] if json.loads(s.lead) else "") for s in statements if s.kind == "row"]


TITLE = [(60, 70, "1.1 Refuse"), (60, 90, "The output shall be as follows:")]


def test_a_cell_of_several_lines_stays_with_its_value(tmp_path):
    """The value stands in the middle of the lines of its label, at the height of none of them."""
    found = drawn(tmp_path, (TITLE + [
        (105, 115, "Premises"), (305, 115, "Litres per day"),
        (105, 135, "Restaurant / eating house /"), (105, 149, "canteen / pantry"), (305, 142, "200 per 100 sq m"),
        (105, 165, "Petrol station"), (305, 165, "300 per premises")], grid((100, 300, 480), (102, 122, 155, 172))))
    assert rows(found) == [("Restaurant / eating house / canteen / pantry | 200 per 100 sq m", "Premises | Litres per day"),
                           ("Petrol station | 300 per premises", "Premises | Litres per day")]
    header = next(s for s in found if s.kind == "header")
    assert header.text == "Premises | Litres per day" and all(s.printed for s in found)
    assert {s.clause for s in found} == {"1.1"} and len({s.line_to for s in found}) == 1


def test_a_header_of_several_rows_is_read_from_the_top_down(tmp_path):
    lines = [(100, 100, 480, 100), (200, 120, 480, 120), (100, 140, 480, 140), (100, 160, 480, 160),
             (100, 100, 100, 160), (200, 100, 200, 160), (340, 120, 340, 160), (480, 100, 480, 160)]
    found = drawn(tmp_path, (TITLE + [(105, 114, "Use"), (205, 114, "Travel distance (m)"), (205, 134, "One way"), (345, 134, "Two ways"),
                                      (105, 154, "Offices"), (205, 154, "15"), (345, 154, "45")], lines))
    assert rows(found) == [("Offices | 15 | 45", "Use | Travel distance (m) › One way | Travel distance (m) › Two ways")]


def test_a_header_goes_on_as_long_as_its_first_cell(tmp_path):
    lines = [(100, 100, 480, 100), (200, 120, 480, 120), (100, 140, 480, 140), (100, 160, 480, 160), (100, 180, 480, 180),
             (100, 100, 100, 180), (200, 100, 200, 180), (480, 100, 480, 180)]
    found = drawn(tmp_path, (TITLE + [(105, 124, "Seatway"), (205, 114, "One gangway"), (205, 134, "Seats"), (105, 154, "300"), (205, 154, "7"),
                                      (105, 174, "325"), (205, 174, "8")], lines))
    assert rows(found) == [("300 | 7", "Seatway | One gangway › Seats"), ("325 | 8", "Seatway | One gangway › Seats")]


def test_several_rows_between_two_lines_are_told_apart_by_their_values(tmp_path):
    texts = [(105, 115, "Pool"), (305, 115, "Time"), (105, 135, "Pool for children"), (105, 149, "and beginners"), (305, 135, "2 h"),
             (105, 165, "Pool for others"), (305, 165, "6 h"), (105, 187, "Spa"), (305, 187, "30 min")]
    found = drawn(tmp_path, (TITLE + texts, grid((100, 300, 480), (102, 122, 172, 192))))
    assert [text for text, _ in rows(found)] == ["Pool for children and beginners | 2 h", "Pool for others | 6 h", "Spa | 30 min"]


def test_values_without_lines_between_them_go_to_the_rows_beside_them(tmp_path):
    """1:12, 1:14 and 1:16 are drawn apart, their runs stand in one open column. "1:12 | 6000 9000 12000" would be wrong."""
    lines = [(100, 100, 480, 100), (100, 120, 480, 120), (100, 140, 200, 140), (100, 160, 200, 160), (100, 180, 480, 180),
             (100, 100, 100, 180), (200, 100, 200, 180), (340, 100, 340, 180), (480, 100, 480, 180)]
    texts = [(105, 114, "Gradient"), (205, 114, "Maximum run (mm)"), (345, 114, "Handrails"), (345, 154, "Mandatory")]
    for n, (slope, run) in enumerate((("1:12", "6000"), ("1:14", "9000"), ("1:16", "12000"))):
        texts += [(105, 134 + 20 * n, slope), (205, 134 + 20 * n, run)]
    assert [text for text, _ in rows(drawn(tmp_path, (TITLE + texts, lines)))] == [
        "1:12 | 6000 | Mandatory", "1:14 | 9000 | Mandatory", "1:16 | 12000 | Mandatory"]


def test_the_lowest_row_of_a_header_and_what_stands_above_it_keep_their_order(tmp_path):
    """The header line itself is shown too, not only the names of the columns above each row."""
    lines = [(100, 100, 480, 100), (200, 120, 480, 120), (100, 140, 480, 140), (100, 160, 480, 160),
             (100, 100, 100, 160), (200, 100, 200, 160), (340, 120, 340, 160), (480, 100, 480, 160)]
    found = drawn(tmp_path, (TITLE + [(105, 114, "Use"), (205, 114, "Travel distance (m)"), (205, 134, "One way"), (345, 134, "Two ways"),
                                      (105, 154, "Offices"), (205, 154, "15"), (345, 154, "45")], lines))
    assert [s.text for s in found if s.kind == "header"] == ["Use | Travel distance (m) › One way | Travel distance (m) › Two ways"]


def test_yes_and_no_are_values_and_no_header(tmp_path):
    """All rows of a table of metals but the last one were read as a part of its header."""
    lines = [(100, 100, 480, 100), (200, 120, 480, 120), *((100, y, 480, y) for y in (140, 160, 180)),
             (100, 100, 100, 180), (200, 100, 200, 180), (340, 120, 340, 180), (480, 100, 480, 180)]
    texts = [(105, 114, "Roof"), (205, 114, "Screws"), (205, 134, "Zinc"), (345, 134, "Copper"), (105, 154, "Steel"), (205, 154, "Yes*"), (345, 154, "No"),
             (105, 174, "zinc"), (205, 174, "Yes"), (345, 174, "No")]
    header = "Roof | Screws › Zinc | Screws › Copper"
    assert rows(drawn(tmp_path, (TITLE + texts, lines))) == [("Steel | Yes* | No", header), ("zinc | Yes | No", header)]


def shaded(tmp_path, texts, lines, backgrounds):
    doc = pymupdf.open()
    page = doc.new_page()
    for x0, y0, x1, y1 in backgrounds:
        page.draw_rect((x0, y0, x1, y1), color=None, fill=(0.9, 0.9, 0.9))
    for x, y, words in texts:
        page.insert_text((x, y), words, fontsize=10)
    for x0, y0, x1, y1 in lines:
        page.draw_line((x0, y0), (x1, y1))
    doc.save(tmp_path / "code.pdf")
    return document_statements({"id": "code", "file": "code.pdf", "numbered": True, "title": "Code"}, tmp_path)


def test_a_coloured_background_behind_every_line_does_not_cut_a_cell(tmp_path):
    """The Accessibility Code paints one box behind each line of a header cell. They are no cells of their own."""
    texts = TITLE + [(105, 120, "Use"), (310, 114, "Smallest width of"), (310, 134, "the main path"), (105, 154, "Shops"), (310, 154, "1.2 m")]
    found = shaded(tmp_path, texts, grid((100, 300, 480), (100, 140, 160)), [(306, 100, 474, 120), (306, 120, 474, 140)])
    assert rows(found) == [("Shops | 1.2 m", "Use | Smallest width of the main path")] and all(s.printed for s in found)
    levels = shaded(tmp_path, texts, grid((100, 300, 480), (100, 140, 160)) + [(300, 120, 480, 120)], [])
    assert rows(levels) == [("Shops | 1.2 m", "Use | Smallest width of › the main path")], "a drawn line does cut it"


def test_a_line_of_text_through_two_backgrounds_is_one_header_cell(tmp_path):
    """Table 5 of the Accessibility Code: the header read "Maximum run ramp (mm) | of", so no row had a header."""
    texts = TITLE + [(105, 114, "Gradient"), (205, 114, "Maximum run of the"), (205, 132, "ramp (mm)"), (355, 114, "Handrails"), (105, 154, "1:12"), (205, 154, "6000"), (355, 154, "Yes"),
                     (105, 174, "1:14"), (205, 174, "9000"), (355, 174, "Yes")]
    whole = grid((100, 200, 350, 480), (100, 140, 160, 180))
    found = shaded(tmp_path, texts, whole + [(260, 100, 260, 140)], [])
    assert rows(found)[0] == ("1:12 | 6000 | Yes", "Gradient | Maximum run of the ramp (mm) | Handrails")
    apart = [t for t in texts if t[1] != 132 and t[0] != 205 or t[1] > 140] + [(205, 114, "Run"), (265, 114, "Rise")]
    found = shaded(tmp_path, apart, whole + [(260, 100, 260, 140)], [])
    assert rows(found)[0][1] == "Gradient | Run › Rise | Handrails", "two columns over one wide cell stay two"


def test_a_first_row_of_values_only_names_the_columns(tmp_path):
    """"60 mm | 90 mm | ..." says nothing without the viewing distances above it."""
    xs, first, second = (100, 200, 270, 340, 410, 480), ("Distance", "to 6 m", "6 to 9 m", "9 to 12 m", "12 m or more"), ("Height", "60 mm", "90 mm", "120 mm", "150 mm")
    first = ("Distance", "0 to 6 m", *first[2:])
    texts = [(x + 5, y, words) for y, cells in ((114, first), (134, second)) for x, words in zip(xs, cells)]
    found = drawn(tmp_path, (TITLE + texts, grid(xs, (100, 120, 140))))
    assert rows(found) == [(" | ".join(second), " | ".join(first))]
    short = [t for t in texts if t[0] < 340]
    found = drawn(tmp_path, (TITLE + short, grid(xs[:4], (100, 120, 140))))
    assert rows(found) == [(" | ".join(first[:3]), ""), (" | ".join(second[:3]), "")], "two values can be the first row of anything"


def test_the_rest_of_a_cell_on_the_next_page_belongs_to_the_table_and_is_not_quoted(tmp_path):
    """"(ii) steel" in such a rest was read as item (ii) of the clause, and all later rows were cited as "1.1(ii)"."""
    first = (TITLE + [(60, 97, "(i) Doors are tested:"), (105, 114, "Item"), (305, 114, "Standard"), (105, 134, "Doors"), (305, 134, "A 1 with")],
             grid((100, 300, 480), (100, 120, 140)))
    second = ([(305, 64, "(ii) steel and"), (305, 78, "(b) timber"), (105, 98, "Walls"), (305, 98, "A 2"), (105, 118, "Floors"), (305, 118, "A 3")],
              grid((100, 300, 480), (50, 84, 104, 124)))
    found = drawn(tmp_path, first, second)
    rest = next(s for s in found if "steel" in s.text)
    assert (rest.kind, rest.text, rest.path) == ("label", "(ii) steel and (b) timber", "(i)") and json.loads(rest.lead)[-1] == ["", "Standard"]
    assert [(s.path, s.text) for s in found if s.kind == "row"][-1] == ("(i)", "Floors | A 3") and rows(found)[-1][1] == "Item | Standard"


def test_a_table_that_goes_on_keeps_its_header_and_its_name(tmp_path):
    first = (TITLE + [(105, 97, "TABLE 1.1A WIDTHS"), (105, 114, "Use"), (305, 114, "Width (m)"), (105, 134, "Shops"), (305, 134, "1.2")], grid((100, 300, 480), (100, 120, 140)))
    second = ([(105, 64, "Schools"), (305, 64, "1.5"), (105, 84, "Hotels"), (305, 84, "1.1")], grid((100, 300, 480), (50, 70, 90)))
    found = drawn(tmp_path, first, second)
    assert rows(found)[1:] == [("Schools | 1.5", "Use | Width (m)"), ("Hotels | 1.1", "Use | Width (m)")]
    assert [(s.page, s.table) for s in found if s.kind == "row"] == [(1, "Table 1.1A"), (2, "Table 1.1A"), (2, "Table 1.1A")]
    other = ([(105, 64, "Schools"), (205, 64, "1.5"), (105, 84, "Hotels"), (205, 84, "1.1")], grid((100, 200, 480), (50, 70, 90)))
    found = drawn(tmp_path, first, other)  # other columns, another table
    assert rows(found)[1:] == [("Schools | 1.5", ""), ("Hotels | 1.1", "")] and [s.table for s in found if s.page == 2] == ["", ""]


def test_only_the_first_table_of_a_page_can_go_on_from_the_page_before(tmp_path):
    first = (TITLE + [(105, 114, "Use"), (305, 114, "Width (m)"), (105, 134, "Shops"), (305, 134, "1.2")], grid((100, 300, 480), (100, 120, 140)))
    other = [(105, 64, "Schools"), (205, 64, "1.5"), (105, 84, "Hotels"), (205, 84, "1.1")]
    same_columns = [(105, 204, "Pumps"), (305, 204, "8"), (105, 224, "Fans"), (305, 224, "9")]
    found = drawn(tmp_path, first, (other + same_columns, grid((100, 200, 480), (50, 70, 90)) + grid((100, 300, 480), (190, 210, 230))))
    assert rows(found)[1:] == [("Schools | 1.5", ""), ("Hotels | 1.1", ""), ("Pumps | 8", ""), ("Fans | 9", "")]


def test_a_line_that_calls_a_table_an_example_stays_with_every_row(tmp_path):
    """The lift guide prints it above the table. Without it, a made-up score was quoted as an answer."""
    note = "Example of a score (for illustration only)"
    table = [(105, 114, "Fault"), (305, 114, "Score"), (105, 134, "Door"), (305, 134, "5"), (105, 154, "Lamp"), (305, 154, "4")]
    lines = grid((100, 300, 480), (100, 120, 140, 160))
    found = drawn(tmp_path, ([(60, 70, "Faults are counted."), (105, 92, note), *table], lines), numbered=False)
    assert [json.loads(s.lead) for s in found if s.kind == "row"] == [[["", note], ["", "Fault | Score"]]] * 2
    found = drawn(tmp_path, ([(60, 70, "Faults are counted."), (105, 92, "Score of a lift"), *table], lines), numbered=False)
    assert [json.loads(s.lead) for s in found if s.kind == "row"] == [[["", "Fault | Score"]]] * 2, "other lines above a table are not its name"


def test_a_label_of_a_group_leads_its_rows(tmp_path):
    found = drawn(tmp_path, (TITLE + [
        (105, 114, "Use"), (305, 114, "Width (m)"), (105, 134, "ASSEMBLY"), (105, 154, "Theatre"), (305, 154, "1.8"),
        (105, 174, "Cinema"), (305, 174, "1.6")],
        [(100, y, 480, y) for y in (100, 120, 140, 160, 180)] + [(100, 100, 100, 180), (480, 100, 480, 180), (300, 100, 300, 120), (300, 140, 300, 180)]))
    assert [json.loads(s.lead)[-2:] for s in found if s.kind == "row"] == [[["", "ASSEMBLY"], ["", "Use | Width (m)"]]] * 2


def test_labels_to_the_left_of_the_lines_belong_to_their_rows(tmp_path):
    found = drawn(tmp_path, (TITLE + [(305, 114, "WC"), (395, 114, "Urinal"), (105, 134, "Up to 20 men"), (305, 134, "1"), (395, 134, "2"),
                                      (105, 154, "Up to 40 men"), (305, 154, "2"), (395, 154, "4")], grid((300, 390, 480), (100, 120, 140, 160))))
    assert rows(found) == [("Up to 20 men | 1 | 2", " | WC | Urinal"), ("Up to 40 men | 2 | 4", " | WC | Urinal")]


def test_a_frame_around_text_is_no_table(tmp_path):
    texts = [(105, 114, "Doors shall be 900 mm wide."), (105, 134, "Paths shall be 1200 mm wide."), (105, 154, "Ramps shall be dry.")]
    found = drawn(tmp_path, (TITLE + texts, grid((100, 470, 480), (100, 120, 140, 160))))
    assert not rows(found) and any(s.text == "Doors shall be 900 mm wide." for s in found)


def test_two_marks_beside_framed_text_make_no_table(tmp_path):
    texts = [(105, 114 + 20 * n, f"Doors of type {word} shall be closed.") for n, word in enumerate(("one", "two", "three", "four", "five", "six"))]
    found = drawn(tmp_path, (TITLE + texts + [(472, 114, "x"), (472, 154, "x")], grid((100, 470, 480), range(100, 221, 20))))
    assert not rows(found) and sum("shall be closed." in s.text for s in found) == 6


def test_text_between_the_cells_is_handed_back():
    piece = lambda text, x, y, line: {"text": text, "x0": x, "x1": x + 10, "y0": y, "y1": y + 10, "line": line, "size": 10, "bold": False}
    pieces = [piece("Use", 12, 2, 0), piece("Width", 62, 2, 1), piece("Shops", 12, 42, 2), piece("8", 62, 42, 3), piece("Note", 12, 22, 4)]
    found, _, _ = read_table([[(0, 0, 50, 15), (50, 0, 100, 15)], [(0, 40, 50, 55), (50, 40, 100, 55)]], pieces, [])
    assert len(found) == 2 and [p["text"] for p in left_out(pieces, found)] == ["Note"]


def test_a_drawing_without_cells_is_no_table():
    assert read_table([[None, None], [None]], [], []) is None


def test_a_line_of_text_through_two_cells_is_cut_between_its_words():
    piece = {"text": "Target Bonus", "x0": 12, "y0": 2, "x1": 90, "y1": 12, "line": 0, "size": 10, "bold": False}
    values = [{**piece, "text": t, "x0": x, "x1": x + 10, "y0": 22, "y1": 32, "line": n} for n, (t, x) in enumerate((("8", 12), ("9", 62)), start=1)]
    words = [(12, 2, 40, 12, "Target"), (60, 2, 90, 12, "Bonus")]
    found, _, goes_on = read_table([[(0, 0, 50, 15), (50, 0, 100, 15)], [(0, 20, 50, 35), (50, 20, 100, 35)]], [piece, *values], words)
    assert [[c.text for c in row.cells] for row in found] == [["Target", "Bonus"], ["8", "9"]] and found[0].is_header and not goes_on


@pytest.mark.parametrize("numbered", [True, False])
def test_a_number_in_a_table_starts_no_clause_and_no_section(tmp_path, numbered):
    found = drawn(tmp_path, ([(60, 70, "1.1 Doors"), (105, 114, "No."), (305, 114, "Item"), (105, 134, "1.2 Paths"), (305, 134, "Dry"),
                              (105, 154, "1.3 Ramps"), (305, 154, "Flat")], grid((100, 300, 480), (100, 120, 140, 160))), numbered=numbered)
    assert {s.clause for s in found} == ({"1.1"} if numbered else {""}) and not any("1.2" in s.heading for s in found)
