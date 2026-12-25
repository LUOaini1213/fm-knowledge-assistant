"""PDF -> statements that can be quoted word for word.

A statement is one sentence, list item or table row, together with the words that introduce it ("Every landing must:"),
its clause number, its place in the clause ("a.(3)") and the PDF page it is printed on. Text is read by its position on
the page, so a list marker stays with its item and the cells of one table row stay together. Tables that are drawn with
lines are read cell by cell (tables.py).

Documents without clause numbers are cited by page. The titles that they print ("3.3.3 Condensate pipes", or the question
"Q5 Can I ...?" above its answer) are kept as the heading, because they say what the sentences below them are about.

Amendment tables print clauses as they were before a change. They are never turned into statements.

Every statement is compared with the plain text of its page. If its words do not stand there in the same order (cells of
a table that ran into each other, for example), it is marked and never quoted. A list marker is shown only where the page
prints it directly in front of the statement.
"""
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

import pymupdf

from .parse import PAGE_NUMBER, page_lines, running_lines
from .tables import HEADER_JOIN, left_out, read_table

CLAUSE_NO = re.compile(r"^(?:CLAUSE\s+)?(\d{1,2}(?:\.\d{1,3}){1,4})\.?(?=\s|$)\s*(.*)$")
ANNEX = re.compile(r"^(ANNEX|APPENDIX)\s+(\d{0,2}(?:\.\d{1,2})?[A-Z]?)\b[\s:–-]*(.*)$")
CHAPTER = re.compile(r"^(?:CHAPTER\s+(\d{1,2})\b|Chapter\s+(\d{1,2})(?::| -))\s*(.*)$")
TABLE = re.compile(r"^(?:TABLE|Table)\s+(\d[\w.()]*)")
OLD_TEXT = re.compile(r"clause before amendment", re.I)
SECTION = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,3})\.?\s+([A-Z“(].{2,120})$")  # "3.3.3 Condensate pipes" in a guide cited by page
PART = re.compile(r"^(?:CHAPTER|SECTION|PART|ANNEX|APPENDIX) \w+\b(?!\.)", re.I)  # "SECTION 3 - MECHANICAL SYSTEM"
QUESTION, ANSWER = re.compile(r"^(Q\d{1,3})\b[\s.:]*(.*)$"), re.compile(r"^A\d{1,3}\b")
CAPTION = re.compile(r"(?:Figure|Table|Diagram|Photo) \d", re.I)
CELLS = re.compile(rf" \| |{HEADER_JOIN}")
CONTENTS_LINE = re.compile(r"[.…]{4,}[\s|]*(?:\d{1,3}|[ivxl]{1,6})$")  # "2.1 Doors ........ 14"
_TOKEN = r"(?:[a-z]|[ivx]{1,5}|\d{1,2})"
MARKER = re.compile(rf"(?:\({_TOKEN}\)|{_TOKEN}\.(?!\d)|{_TOKEN}\)|[•▪●◦➢\uf0b7]|[-–](?= [A-Z“\"]))(?=\s|$|[A-Z“])")
ROMAN = {r: n for n, r in enumerate("i ii iii iv v vi vii viii ix x xi xii".split(), start=1)}
END = re.compile(r"[.:;!?][”\"’)]?$")
UNFINISHED = re.compile(r"(?:\b(?:and|or|of|the|to|in|by|for|with|an?|at|on|be|than|not|shall|must|is|are|as|"
                        r"Table|Figure|Diagram|Section|[Cc]lause)|\bCl\.|[,(/–-])$")
# A full stop ends a sentence unless it belongs to a common abbreviation ("Cl. 2.3", "e.g. a door").
SENTENCE = re.compile("".join(rf"(?<!\b{re.escape(a)}\.)" for a in (
    "Cl", "cl", "No", "no", "Nos", "nos", "e.g", "i.e", "etc", "approx", "Fig", "min", "max", "vs", "sq", "Ref", "para"))
    + r"(?<=[.!?])[”\"’)]?\s+(?=[“\"(]?[A-Z])")
INTRODUCES = re.compile(r":$|[a-z,] [–-]$")  # "Every landing must:", "a structure on a flotation system that -"
NOTE = re.compile(r"(?:Notes?|Exceptions?|Advisory)(?:\s\d+)?:?")
ADVICE = re.compile(r"Advisory to clauses? \d[\w., ()]*$")  # the title of a box in the Accessibility Code: advice, no requirement
WORKED_EXAMPLE = re.compile(r"Worked Example|Example \d", re.I)  # in the guides; goes on to the end of its section
EXAMPLE = re.compile(rf"{WORKED_EXAMPLE.pattern}|LCC Example|Sample clause|.*\(for illustration only\)", re.I)  # no requirement either
CHAPTER_TABLE = re.compile(r"TABLE \d{1,2}[A-Z]\b(?!\.)", re.I)  # "TABLE 11A" belongs to chapter 11 and to no list item
CONTINUES = re.compile(r"(?:It|This|These|Those|They|Such|However|Otherwise|In (?:such|this|these))\b")


@dataclass
class Statement:
    doc_id: str
    clause: str     # "9.7.2", "Annex 3A", or "" in a document without clause numbers
    path: str       # list markers from the outside in: "a.(3)" is item (3) of item a.
    table: str      # "Table 9.7.3a" for a table row, else ""
    heading: str    # titles of the clause and of the clauses above it; in a document cited by page, of the section
    page: int       # PDF page the statement starts on
    kind: str       # sentence | row | header (of a drawn table) | label (words side by side, mostly in a drawing)
    lead: str       # JSON list of [marker, words] that introduce the statement, outermost first; only printed words.
    #                 "(d) …" is a marker that the page does not print directly in front of these words
    mark: str       # list marker of the item that the statement belongs to
    mark_printed: bool  # does the page print the marker directly in front of the text?
    text: str       # as printed; the cells of a table row are separated by " | "
    printed: bool   # do these words stand in this order in the plain text of the page?
    line_from: int  # lines of the whole clause (see parse.Chunk)
    line_to: int


@dataclass
class Row:
    page: int
    cells: list
    x0: float
    x1: float
    lines: list          # running numbers of the text lines in this row
    starts_clause: bool = False
    clause: str = ""
    x_after_marker: float | None = None  # where the words start that follow a list marker, if they are set apart
    y: float = 0.0
    size: float = 0.0    # of the letters
    bold: bool = False
    header: list | None = None  # only in a drawn table: what stands above the cells
    table: int | None = None    # only in a drawn table: its number on the page
    is_header: bool = False
    goes_on: bool = False       # only in a drawn table: it began on the page before
    section: list = field(default_factory=list)  # in a document cited by page: [title, title of the part, ...]
    example: str = ""           # in a document cited by page: "Worked Example 2", when the row belongs to it

    @property
    def text(self):
        return " ".join(self.cells)


@dataclass
class Item:
    mark: str
    parent: "Item | None"
    position: int                                # number of paragraphs in the clause before this item
    indented: bool = False                       # do its words stand to the right of its marker?
    style: str = ""                              # "(a)", "(i)" and "a." are three styles; one place never has the same style twice
    title: str = ""                              # of a box that stands apart from the lists of its clause: "Advisory to clause 4.4.10"
    paragraphs: list = field(default_factory=list)


@dataclass
class Paragraph:
    item: Item
    kind: str                                    # text | row
    parts: list                                  # [(words, page)]
    position: int
    table: list = field(default_factory=list)    # caption and header rows of the table a row belongs to
    sentences: list = field(default_factory=list)


# ---------- rows of a page ----------
def _page_rows(page_no, pieces):
    """Group text pieces of the same height into rows; a wide gap starts a new cell."""
    pieces.sort(key=lambda p: ((p["y0"] + p["y1"]) / 2, p["x0"]))
    groups = []
    for p in pieces:
        middle, height = (p["y0"] + p["y1"]) / 2, p["y1"] - p["y0"]
        if groups and middle - groups[-1][0] < 0.5 * min(height, groups[-1][1]):
            groups[-1][2].append(p)
        else:
            groups.append((middle, height, [p]))
    rows = []
    for _, height, group in groups:
        group.sort(key=lambda p: p["x0"])
        cells = [group[0]["text"]]
        for left, right in zip(group, group[1:]):
            number_or_marker = len(cells) == 1 and (MARKER.fullmatch(cells[0]) or CLAUSE_NO.fullmatch(cells[0]))
            if right["x0"] - left["x1"] > 1.2 * height and not number_or_marker:
                cells.append(right["text"])
            else:
                cells[-1] += " " + right["text"]
        lines = [p["line"] for p in group if p["line"] is not None]
        if lines or len(group) > 2:  # otherwise a running header or a page number
            rows.append(Row(page_no, cells, group[0]["x0"], group[-1]["x1"], lines,
                            x_after_marker=group[1]["x0"] if len(group) > 1 and MARKER.fullmatch(group[0]["text"]) else None,
                            y=group[0]["y0"], size=max(p["size"] for p in group), bold=all(p["bold"] for p in group)))
    return rows


def _drawn_tables(page, page_no, pieces, before):
    """(rows of the tables that are drawn with lines, the pieces of text outside of them, what the next page needs)."""
    rows, words = [], [w[:5] for w in page.get_text("words")]
    inside = lambda p, box: box[0] <= (p["x0"] + p["x1"]) / 2 <= box[2] and box[1] <= (p["y0"] + p["y1"]) / 2 <= box[3]
    last = None
    for number, drawn in enumerate(page.find_tables(strategy="lines").tables):
        box = drawn.bbox
        within = [p for p in pieces if inside(p, box)]
        found = read_table([row.cells for row in drawn.rows], within, words, before)
        before = None  # only the first table of a page can go on from the page before
        if found is None:
            continue
        last = found[1]
        pieces = [p for p in pieces if not inside(p, box)] + left_out(within, found[0])
        labels = {}  # labels of the rows that stand to the left of the lines
        for i, row in enumerate(found[0]):
            if len(row.cells) > 1 and not row.is_header:
                labels[i] = [p for p in pieces if p["x1"] <= box[0] + 3 and abs((p["y0"] + p["y1"]) / 2 - row.y) < 3
                             and not MARKER.fullmatch(p["text"])]
        if sum(map(bool, labels.values())) < 0.5 * len(labels):
            labels = {}
        for i, row in enumerate(found[0]):
            if len(row.cells) == 1 and not row.header:  # a title, or running text across the table
                rows += _page_rows(page_no, row.cells[0].pieces)
                continue
            texts, header, taken = [c.text for c in row.cells], list(row.header), [p for c in row.cells for p in c.pieces]
            if row.is_header:
                texts = header[0].split(" | ")
            if labels.get(i):
                texts.insert(0, " ".join(p["text"] for p in labels[i]))
                header[-1:] = [f" | {header[-1]}"] if header else []
                taken += labels[i]
                pieces = [p for p in pieces if all(p is not q for q in labels[i])]
            lines = sorted({p["line"] for p in taken if p["line"] is not None})
            rows.append(Row(page_no, texts, min(p["x0"] for p in taken), max(p["x1"] for p in taken), lines, y=row.y,
                            header=header, table=number, is_header=row.is_header, goes_on=found[2]))
    return rows, pieces, last


def read_rows(pdf_path, skip_pages=0):
    """Rows of the document from top to bottom, without running headers, footers and amendment tables."""
    pages = []
    for page in pymupdf.open(pdf_path):
        lines = [ln for block in page.get_text("dict")["blocks"] for ln in block.get("lines", [])]
        pages.append([("".join(s["text"] for s in ln["spans"]).strip(), ln["bbox"], ln["dir"], max(s["size"] for s in ln["spans"]),
                       all("Bold" in s["font"] or s["flags"] & 16 for s in ln["spans"] if s["text"].strip())) for ln in lines])
    repeat = running_lines([[line[0] for line in lines] for lines in pages])
    out, line, table_before, document = [], 0, None, pymupdf.open(pdf_path)
    for page_no, lines in enumerate(pages, start=1):
        if page_no <= skip_pages:
            continue
        pieces = []
        for text, (x0, y0, x1, y1), direction, size, bold in lines:
            if not text:
                continue
            kept = text not in repeat and not PAGE_NUMBER.fullmatch(text)  # the same lines as parse.page_lines
            if abs(direction[1]) < 0.5:  # vertical text is a label in a drawing
                pieces.append({"text": " ".join(text.split()), "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                               "line": line if kept else None, "size": round(size, 1), "bold": bold})
            line += kept
        drawn, pieces, table_before = _drawn_tables(document[page_no - 1], page_no, pieces, table_before)
        out.append(sorted(drawn + _page_rows(page_no, pieces), key=lambda r: r.y) if drawn else _page_rows(page_no, pieces))
    # Headers and footers that differ only in the page number: "4 7 CHAPTER 4".
    bare = lambda row: re.sub(r"[\d ]", "", row.text)
    edge = Counter(t for rows in out for t in {bare(r) for r in rows[:2] + rows[-2:]})
    running = {t for t, n in edge.items() if n >= max(3, 0.3 * len(out))}
    # A page with several lines that end in dots and a page number is a table of contents, not text to quote.
    contents = lambda rows: sum(bool(CONTENTS_LINE.search(r.text)) for r in rows) >= 3
    return [r for rows in out if not any(OLD_TEXT.search(r.text) for r in rows) and not contents(rows)
            for i, r in enumerate(rows) if not (bare(r) in running and (i < 2 or i >= len(rows) - 2))]


# ---------- clause numbers ----------
def _follows(new, last):
    """True when clause number `new` can come directly after `last`: 2.3 -> 2.3.1, 2.4 or 3.1."""
    if last is None:
        return new[0] <= 2 and new[1] == 1
    options = {last + (1,), last + (1, 1), (last[0] + 1, 1), (last[0] + 1, 1, 1)}
    for i in range(1, len(last)):
        options |= {last[:i] + (last[i] + 1,), last[:i] + (last[i] + 1, 1)}
    return new in options


def _chapter(rows, i, last):
    """(number, title) if row i is a chapter heading: "Chapter 4: ..." or the next number alone in front of a title.

    A number alone also starts a line of a checklist ("10 | Clear of obstruction"). It is a chapter only if the next
    clause number belongs to it and no line with a higher number comes first.
    """
    row = rows[i]
    if (m := CHAPTER.match(row.text)) and len(row.text) < 120:
        return int(m[1] or m[2]), m[3]
    number = (last or (0,))[0] + 1
    if len(row.cells) == 2 and row.cells[0] == str(number) and row.cells[1][:1].isupper():
        for later in rows[i + 1:]:
            if len(later.cells) > 1 and later.cells[0].isdigit() and int(later.cells[0]) > number:
                return None
            if m := CLAUSE_NO.match(later.text):
                return (number, row.cells[1]) if m[1].split(".")[0] == str(number) else None
    return None


def label_clauses(rows, numbered, unlabelled=None):
    """Set the clause of every row and return {clause or chapter: title}.

    An annex counts its own sections again from 1; their numbers are set in bold: "Appendix 02, 4.1".
    unlabelled: {page: title} of annexes whose title stands only in the contents (sources.json, "annex_pages").

    Codes also print clause numbers in cross-references and measurements at the start of a line. A number starts a
    clause only if it is the next one in order, or a later one in the same chapter followed by a title.
    """
    titles, last, clause, open_title, annex_name = {}, None, "", None, ""
    unlabelled = dict(unlabelled or {})
    for i, row in enumerate(rows):
        if m := ANNEX.match(unlabelled.pop(str(row.page), "")):
            clause, row.starts_clause = f"{m[1].title()} {m[2]}", True
            titles[clause], annex_name = m[3], clause
        if row.header is not None:  # a number in a drawn table is no clause number
            row.clause = clause
            continue
        annex, m = ANNEX.match(row.text), CLAUSE_NO.match(row.text) if numbered else None
        if open_title and not m and (not titles[open_title] or UNFINISHED.search(titles[open_title].lower())):
            titles[open_title] = f"{titles[open_title]} {row.text}".strip()  # a chapter title on the next row
        open_title = None
        if annex and len(row.text) < 120:
            clause = annex_name = f"{annex[1].title()} {annex[2]}"
            row.starts_clause = True
            titles.setdefault(clause, annex[3])
        elif numbered and (chapter := _chapter(rows, i, last)):
            clause, row.starts_clause, open_title = "", True, str(chapter[0])
            titles[open_title] = chapter[1]
        elif m and not re.fullmatch(r"[\d.\s]+(mm|m|%)?", m[2] or "x"):
            number = tuple(int(n) for n in m[1].split("."))
            titled = re.match(r"[A-Z“\"(]", m[2]) and last and number > last and (
                number[0] == last[0] or number[:2] == (last[0] + 1, 1))
            if _follows(number, last) or titled:
                last, clause, annex_name, row.starts_clause = number, m[1], "", True
                titles[clause] = m[2]
            elif annex_name and row.bold:
                clause, row.starts_clause = f"{annex_name}, {m[1]}", True
                titles[clause] = m[2]
        row.clause = clause
    return titles


def label_sections(rows):
    """Set the printed section titles of every row of a document that is cited by page.

    A title is set in bold or large letters and starts with a number that comes later than the last one: "3.3.3 Condensate
    pipes". "CHAPTER 2" and titles in still larger letters end the section above them and start to count again. In a
    document of questions and answers the question is the title of its answer.
    """
    letters = Counter()
    for row in rows:
        letters[row.size] += len(row.text)
    body, titles, section, wraps = letters.most_common(1)[0][0], {}, [], None
    last = {True: (0,), False: (0,)}  # the last title of a whole chapter, and of a part of a chapter
    chapter_size = 1.25 * body
    plain = lambda row: re.sub(r"\(.*?\)|[^a-z]", "", row.text.lower())
    often = {text for text, n in Counter(map(plain, rows)).items() if n > 2}  # "Assessment (1 point)" is a part of many sections
    asks = sum(bool(ANSWER.match(row.text)) for row in rows) > 2  # "Q1" can also stand in a drawing
    for row in rows:
        strong = row.bold or row.size > 1.05 * body  # never in a drawn table, whose rows have no size
        question, m = asks and row.header is None and QUESTION.match(row.text), strong and SECTION.match(row.text)
        number = tuple(int(n) for n in m[1].split(".")) if m else ()
        whole = len(number) == 1
        if question:
            section, wraps = [f"{question[1]} {question[2]}".strip()], "question"
        elif wraps == "question" and not ANSWER.match(row.text):
            section[0] += " " + row.text
        elif m and last[whole] < number and number[0] <= last[whole][0] + 1 and (row.size > 1.05 * body or not whole):
            last[whole], titles[number] = number, m[2]
            chapter_size = row.size if whole else chapter_size
            known = [number[:i] for i in range(1, len(number)) if number[:i] in titles and (i > 1 or number[:1] == last[True])]
            section = [f"{'.'.join(map(str, n))} {titles[n]}" for n in known + [number]]
            wraps = (row.size, number) if len(m[2]) > 40 else None
        elif strong and wraps and wraps != "question" and wraps[0] == row.size and not MARKER.match(row.text) \
                and not row.text.endswith(":"):  # a long title goes on in the next line
            titles[wraps[1]] += " " + row.text
            section[-1] += " " + row.text
            wraps = None
        elif strong and (PART.match(row.text) or (row.size > 1.05 * chapter_size and row.text[0].isupper() and is_title(row.text.rstrip(":"))
                                                  and not CAPTION.match(row.text) and plain(row) not in often)):
            section, wraps, last[True] = [row.text], None, (0,)
        else:
            wraps = None
        row.section = section


def label_examples(rows):
    """Set the title of the example that a row belongs to: "Worked Example 2". It goes on up to the next section title."""
    example, section = "", None
    for row in rows:
        if row.section is not section:
            example, section = "", row.section
        if WORKED_EXAMPLE.match(row.text) and len(row.text) < 140:
            example = row.text
        row.example = example


def is_title(text):
    return (len(text) < 140 and text[:1].isalnum() and not END.search(text) and not UNFINISHED.search(text)
            and not re.search(r"\b(?:shall|must|should|is|are)\b", text))


def heading(clause, titles):
    """Titles of the chapter, of the clauses above this one and of the clause itself: "4 COOLING TOWER > 4.2 Siting"."""
    if not re.match(r"\d", clause):
        annex, _, section = clause.partition(", ")
        return f"{annex} {titles.get(annex, '')}".strip() + (f" > {section} {titles[clause]}" if section else "")
    parts = clause.split(".")
    chain = [".".join(parts[:i]) for i in range(1, len(parts) + 1)]
    return " > ".join(f"{c} {titles[c]}" for c in chain if is_title(titles.get(c, "")))


# ---------- lists, paragraphs and tables inside a clause ----------
def _readings(marker):
    """Possible (style, value) readings of a list marker: "(i)" is roman one or the ninth letter."""
    token = marker.strip("().")
    if not token.isalnum():
        return [("bullet", 0)]
    shape = marker.replace(token, "#", 1)
    if token.isdigit():
        return [(shape + "1", int(token))]
    letter = [(shape + "a", ord(token) - 96)] if len(token) == 1 else []
    return letter + ([(shape + "i", ROMAN[token])] if token in ROMAN else []) or [(shape + "a", 0)]


def _place(levels, marker, x):
    """(depth, style, value) of a marker, given the open list levels [(style, value, x, item)]."""
    readings = _readings(marker)
    for depth in range(len(levels) - 1, -1, -1):  # the next item of an open list
        style, value, left, _ = levels[depth]
        inside = len(readings) > 1 and x > left + 8  # "(i)" further to the right than "(h)" is the first item inside (h)
        for s, v in readings:
            if s == style and (abs(left - x) < 4 if s == "bullet" else v == value + 1 and not (inside and style.endswith("a"))):
                return depth, s, v
    if readings[0][0] == "bullet":
        return sum(1 for level in levels if level[2] < x - 3), "bullet", 0
    first = [r for r in readings if r[1] == 1]
    if first:  # the first item of a new list, which cannot stand left of the list it belongs to
        for depth, (style, _, left, _) in enumerate(levels):
            if style == first[-1][0] and abs(left - x) < 4:  # the numbers start again: "10. Cavity wall ... 1. Steel frame"
                return depth, *first[-1]
        return sum(1 for level in levels if level[2] <= x + 3), *first[-1]
    for depth in range(len(levels) - 1, -1, -1):  # a list with a gap in its numbering
        for s, v in readings:
            if s == levels[depth][0] and v > levels[depth][1]:
                return depth, s, v
    return sum(1 for level in levels if level[2] < x - 3), *readings[0]


def ends_item(item, cells):
    """Does a new line that starts right below the marker of `item` end the item?

    It does when the words of the item are set to the right of its marker. It does not when the item is a heading
    ("b. Fire separation"): such headings stand above their text, which often starts at the same place as the marker.
    A line that goes on with an unfinished sentence does not end it either.
    """
    if not item.indented or not item.paragraphs:
        return False
    first, last = (" ".join(words for words, _ in item.paragraphs[n].parts) for n in (0, -1))
    goes_on = len(cells) == 1 and not END.search(last) and not re.match(r"[A-Z“\"*]", cells[0])
    return not is_title(first) and not goes_on


def paragraphs(rows, right):
    """Split the rows of one clause into paragraphs and table rows, each attached to its list item."""
    item = root = Item("", None, 0)
    out, levels = [], []
    closed = []   # the list levels as they were before text further left interrupted them
    lines = []    # last line of each paragraph that may still go on, one per column of text
    table = None  # {"caption": str, "header": [..], "body": bool}

    def add(kind, text, page, **extra):
        p = Paragraph(item, kind, [(text, page)], len(out), **extra)
        item.paragraphs.append(p)
        out.append(p)
        return p

    for row in rows:
        cells = list(row.cells)
        if row.header is not None:
            if not table or table.get("drawn") != (row.page, row.table) and table["body"] and not row.goes_on:
                above = " ".join(words for words, _ in out[-1].parts) if out and out[-1].kind == "text" else ""
                table = {"caption": above if EXAMPLE.match(above) else "", "header": [], "body": False}
            table |= {"body": True, "drawn": (row.page, row.table)}
            # One cell alone is the rest of a cell from the page before. Without its first words it cannot be quoted.
            add("header" if row.is_header else "row" if len(cells) > 1 else "label", " | ".join(cells), row.page,
                table=[t for t in [table["caption"]] + ([] if row.is_header else row.header) if t])
            lines = []
            continue
        marker = None
        if row.starts_clause and (m := CLAUSE_NO.match(cells[0])):
            cells = [c for c in [m[2]] + cells[1:] if c]
        elif not row.starts_clause and (marker := MARKER.match(cells[0])):
            depth, style, value = _place(levels, marker[0], row.x0)
            if value != 1 and not (depth < len(levels) and levels[depth][:2] == (style, value - 1)):  # "(b)" after a note below item (a)
                for d in range(len(closed) - 1, -1, -1):
                    if closed[d][:2] in [(s, v - 1) for s, v in _readings(marker[0])] and abs(closed[d][2] - row.x0) < 4:
                        levels, depth, (style, value) = closed[:], d, (closed[d][0], closed[d][1] + 1)
                        break
            del levels[depth:]
            item = Item(marker[0], levels[-1][3] if levels else root, len(out),
                        indented=row.x_after_marker is not None and row.x_after_marker > row.x0 + 3, style=style)
            levels.append((style, value, row.x0, item))
            cells = [c for c in [cells[0][marker.end():].strip()] + cells[1:] if c]
            lines, table = [], None
        elif ADVICE.match(row.text):  # its list is not a part of the list above it
            item = root = Item("", None, len(out), title=row.text)
            levels, closed, lines, table = [], [], [], None
        elif not row.starts_clause and levels and levels[-1][2] > row.x0 + 3:  # text further left ends the list item
            closed = levels[:]
            while levels and levels[-1][2] > row.x0 + 3:
                levels.pop()
            item, lines = levels[-1][3] if levels else root, []
        if not cells:
            continue
        if marker is None and not row.starts_clause and levels and item is levels[-1][3]:
            if row.x0 > levels[-1][2] + 3:
                if len(cells) == 1 and not table and lines and not END.search(lines[-1]["text"]):
                    item.indented = True  # a sentence goes on to the right of the marker
            elif ends_item(item, cells):  # the list stays open: its next item may follow
                item, lines, table = item.parent, [], None
        if NOTE.fullmatch(cells[0]):  # "Note 1" set in front of running text is not a table
            cells = [" ".join(cells)]
        text = " ".join(cells)
        # A row goes on with the paragraph above it, not with text beside it: a label next to a cell of several lines.
        above = next((ln for ln in reversed(lines) if min(row.x1, ln["x1"]) > max(row.x0, ln["x0"])), None)
        # Room for the next word at the end of the row above means that the line was broken on purpose.
        room = above and above["x1"] + above["char"] * (len(text.split()[0]) + 1.5) < right
        runs_on = above and not room and not END.search(above["text"])
        if TABLE.match(text) and len(text) < 150 and not END.search(text) and not runs_on:
            if CHAPTER_TABLE.match(text):
                item, levels, closed = root, [], []
            table, lines = {"caption": text, "header": [], "body": False}, []
            continue
        if table and table["caption"] and not table["header"] and not table["body"] and len(cells) == 1 \
                and TABLE.fullmatch(table["caption"]):  # "Table 5" with its title on the next row
            table["caption"] += " " + text
            continue
        if len(cells) > 1:
            table = table or {"caption": "", "header": [], "body": False}
            joined = " | ".join(cells)
            add("row" if table["caption"] or re.search(r"\d", joined) else "label", joined, row.page,
                table=[t for t in [table["caption"]] + table["header"][-3:] if t])
            if not table["body"] and not re.search(r"\d", joined):
                table["header"].append(joined)  # rows without numbers at the top head the rows below them
            else:
                table["body"] = True
            lines = []
            continue
        if table and row.x1 > 0.85 * right:  # running text after a table
            table = None
        if above and not (room and re.match(r"[A-Z“\"\d]", text) and not UNFINISHED.search(above["text"])):
            paragraph = above["paragraph"]
            paragraph.parts.append((text, row.page))
        else:
            paragraph = add("text", text, row.page)
        lines = [ln for ln in lines if ln is not above] + [{"text": text, "x0": row.x0, "x1": row.x1, "paragraph": paragraph,
                                                           "char": (row.x1 - row.x0) / len(row.text)}]
    return out


def split_sentences(parts):
    """[(sentence, page)] from [(words, page)]; the page is where the sentence starts."""
    text, starts = "", []
    for words, page in parts:
        broken = re.search(r"\w-$", text) and words[:1].islower()  # "non-" at the end of a line, "slip" on the next
        text += "" if broken or not text else " "
        starts.append((len(text), page))
        text += words
    cuts = [0] + [m.end() for m in SENTENCE.finditer(text) if re.search(r"[A-Za-z]{2}", text[:m.start()])] + [len(text)]
    return [(text[a:b].strip(), [p for at, p in starts if at <= a][-1]) for a, b in zip(cuts, cuts[1:]) if text[a:b].strip()]


# ---------- statements ----------
def _introduction(item, before):
    """The words in `item` that introduce the list after it: its title and the nearest text ending with a colon or a dash."""
    texts = [p.sentences[-1][0] for p in item.paragraphs if p.kind == "text" and p.position < before]
    if not texts:
        return []
    title = [texts[0]] if item.mark and is_title(texts[0]) else []
    colon = [t for t in texts[-4:] if INTRODUCES.search(t)][-1:]
    return title + (colon if colon != title else []) or ([texts[-1]] if is_title(texts[-1]) else [])


def _clause_statements(rows, right):
    """(marks, lead, mark, kind, table, text, page) for the statements of one clause, in reading order."""
    ps = paragraphs(rows, right)
    for p in ps:
        p.sentences = split_sentences(p.parts) if p.kind == "text" else p.parts
    for p in ps:
        marks, lead, item, styles = [p.item.mark], [], p.item, [p.item.style]
        while item.parent:
            words = _introduction(item.parent, item.position)
            lead[:0] = [[item.parent.mark if i == 0 else "", w] for i, w in enumerate(words)] or (
                [[item.parent.mark, ""]] if item.parent.mark else [])
            item = item.parent
            marks.insert(0, item.mark)
            styles.append(item.style)
        own = [q for q in p.item.paragraphs if q.kind == "text" and q.position < p.position]
        title = next((q.sentences[-1][0] for q in own[-1:] if q.position == p.position - 1 and is_title(q.sentences[-1][0])),
                     own[0].sentences[-1][0] if own and p.item.mark and is_title(own[0].sentences[-1][0]) else None)
        if title:
            lead.append([p.item.mark, title])
        elif p.kind != "text" and p.item.mark:
            lead += [[p.item.mark if i == 0 else "", w] for i, w in enumerate(_introduction(p.item, p.position) or [""])]
        lead += [["", words] for words in p.table if words != title]
        if item.title and p.sentences[0][0] != item.title and [["", item.title]] != lead[:1]:
            lead.insert(0, ["", item.title])
        shown = bool(title) or (p.kind != "text" and p.item.mark)  # the marker already stands in the lead
        for i, (text, page) in enumerate(p.sentences):
            context = [["" if shown else p.item.mark, p.sentences[i - 1][0]]] if i and CONTINUES.match(text) else []
            yield marks, lead + context, "" if shown or context else p.item.mark, p.kind, p.table, text, page


def _squeeze(text):
    return "".join(text.split())


def is_printed(text, page, plain_pages):
    """Does the text stand word for word on the page, or run on to the next? Spaces and line breaks do not matter."""
    found = "".join(plain_pages[page - 1:page + 1])
    return all(part in found or re.fullmatch(r"\d{1,3}|\W+", part)  # parse.page_lines leaves out bare numbers
               for part in map(_squeeze, CELLS.split(text)))


def mark_is_printed(mark, text, page):
    """Does the page (all of its text, without spaces) print the list marker directly in front of the text?"""
    return bool(mark) and _squeeze(mark + text.split(" | ")[0])[:30] in page


def printed_lead(lead, first_page, page, plain_pages, full_pages):
    """The lead-in as it may be shown: without words that the clause does not print in this order up to this page."""
    plain, full = ("".join(pages[first_page - 1:page + 1]) for pages in (plain_pages, full_pages))
    shown = [[mark, words] for mark, words in lead
             if all(cell in plain or cell in full or re.fullmatch(r"\d{1,3}|\W+", cell) for cell in map(_squeeze, CELLS.split(words)))]
    return [[mark if not mark or not words or mark_is_printed(mark, words, full) else f"{mark} …", words] for mark, words in shown]


def document_statements(source, raw_dir):
    """Statements of one document. Without clause numbers every page is treated as one clause."""
    path, skip = Path(raw_dir) / source["file"], source.get("skip_pages", 0)
    rows = read_rows(path, skip)
    if not rows:
        return []
    titles = label_clauses(rows, source.get("numbered"), source.get("annex_pages"))
    if not source.get("numbered"):
        label_sections(rows)
        label_examples(rows)
    for page in pymupdf.open(path).pages(0, skip):  # chapter titles that are only printed in the table of contents
        for m in filter(None, map(CHAPTER.match, page.get_text().splitlines())):
            titles.setdefault(m[1] or m[2], m[3].strip())
    right = sorted(r.x1 for r in rows)[int(0.95 * len(rows))]
    plain_pages = [_squeeze("".join(lines)) for _, lines in page_lines(path)]
    full_pages = [_squeeze(page.get_text()) for page in pymupdf.open(path)]
    sections = []
    for row in rows:
        if not sections or row.starts_clause or (not source.get("numbered") and (
                row.page != sections[-1][0].page or row.section is not sections[-1][0].section or row.example != sections[-1][0].example)):
            sections.append([])
        sections[-1].append(row)
    out = []
    for section in sections:
        lines = [n for r in section for n in r.lines] or [-1]
        for marks, lead, mark, kind, table, text, page in _clause_statements(section, right):
            clause = section[0].clause
            name = (TABLE.match(table[0]) or [None, ""])[1].rstrip(".") if table else ""
            # A table printed at the end of a chapter belongs to the clause in its number: Table 4.2A -> clause 4.2.
            # Table 11A belongs to chapter 11 and to no clause.
            number = re.match(r"\d{1,2}(?:\.\d{1,3})*", name)
            if number and number[0] in titles and ("." in number[0] or CHAPTER_TABLE.match(table[0])):
                clause = number[0]
            lead = printed_lead(lead, section[0].page, page, plain_pages, full_pages)
            if section[0].example and section[0].example not in (text, *(words for _, words in lead)):
                lead.insert(0, ["", section[0].example])
            out.append(Statement(source["id"], clause if "." in clause or not clause.isdigit() else "", "" if name else "".join(m for m in marks if any(map(str.isalnum, m))),
                                 f"Table {name}" if name else "",
                                 " > ".join(section[0].section) or heading(clause, titles), page,
                                 "sentence" if kind == "text" else kind,
                                 json.dumps(lead, ensure_ascii=False),
                                 mark, mark_is_printed(mark, text, full_pages[page - 1]), text,
                                 is_printed(text, page, plain_pages), min(lines), max(lines) + 1))
    return out


COLUMNS = [f.name for f in fields(Statement)]


def all_statements(sources_path, raw_dir):
    sources = json.loads(Path(sources_path).read_text(encoding="utf-8"))
    return [asdict(s) for source in sources if source.get("file") for s in document_statements(source, raw_dir)]
