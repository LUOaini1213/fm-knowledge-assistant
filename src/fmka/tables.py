"""Tables that are drawn with lines: which words share a cell, and which header stands above a column.

A cell can hold several lines, a header can have several rows, and a label can stand beside several rows. Read by height
alone, such rows fall apart: "food centre / canteen" loses its "200 per 100 sq m". Here the drawn lines decide.
"""
import os
import re
from dataclasses import dataclass, field

os.environ.setdefault("PYMUPDF_SUGGEST_LAYOUT_ANALYZER", "0")  # find_tables() would print an advertisement

HEADER_JOIN = " › "  # "Max Travel Distance (m) › One-way travel": a header with several rows, from the top down
_VALUE = re.compile(r"[^A-Za-z(%]*\d|[-–]$|N\.?A\.?$|(?:Yes|No)[*†^]*$")  # a cell that starts like this holds a value; "(1)" is a list marker
_SLIVER = 10  # a cell narrower than this and without a word is the edge of a coloured background
_CAPTION = re.compile(r"TABLE\b", re.I)


@dataclass
class Cell:
    x0: float
    y0: float
    x1: float
    y1: float
    pieces: list

    @property
    def text(self):
        text = ""
        for p in sorted(self.pieces, key=lambda p: (round(_middle(p)), p["x0"])):
            broken = re.search(r"\w-$", text) and p["text"][:1].islower()  # "non-" at the end of a line, "slip" on the next
            text += ("" if broken or not text else " ") + p["text"]
        return text

    def above(self, other):
        """Do the two stand in one column? They do when they share more than half of the width of the narrower one."""
        return min(self.x1, other.x1) - max(self.x0, other.x0) > 0.5 * min(self.x1 - self.x0, other.x1 - other.x0)


@dataclass
class TableRow:
    y: float
    cells: list             # the filled cells from left to right
    header: list            # what stands above: the label of a group of rows, then the headers of these cells
    is_header: bool = False
    above: list = field(default_factory=list)  # only for the header: the cells of its upper rows


def _middle(p):
    return (p["y0"] + p["y1"]) / 2


def _same_height(p, y):
    return abs(_middle(p) - y) <= 0.5 * (p["y1"] - p["y0"])


def _cut_at_cells(pieces, words, cells):
    """Put every piece of text into its cell. A line of text that runs through several cells is cut between its words."""
    def cell_at(x, y):
        return min((c for c in cells if c.x0 <= x <= c.x1 and c.y0 <= y <= c.y1),
                   key=lambda c: (c.x1 - c.x0) * (c.y1 - c.y0), default=None)
    for p in pieces:
        parts = {}
        for x0, y0, x1, y1, word in words:
            if p["y0"] <= (y0 + y1) / 2 <= p["y1"] and p["x0"] - 1 <= x0 and x1 <= p["x1"] + 1:
                parts.setdefault(id(cell_at((x0 + x1) / 2, _middle(p))), []).append((x0, x1, word))
        if len(parts) < 2 or " ".join(w for part in parts.values() for _, _, w in part) != p["text"]:
            parts = {0: [(p["x0"], p["x1"], p["text"])]}
        for part in parts.values():
            piece = {**p, "x0": part[0][0], "x1": part[-1][1], "text": " ".join(w for _, _, w in part)}
            if cell := cell_at((piece["x0"] + piece["x1"]) / 2, _middle(p)):
                cell.pieces.append(piece)


def _split(top, cells):
    """Several rows can stand between two drawn lines: "Pool for children / Pool for others | 2 h / 6 h".

    A new row starts where every cell has a line, if one of the cells holds nothing but values. The others are one row.
    """
    own, beside = [c for c in cells if c.y0 >= top - 1], [c for c in cells if c.y0 < top - 1]
    values = [c for c in own if len(own) > 1 and all(_VALUE.match(p["text"]) for p in c.pieces)]
    starts = [_middle(p) for p in values[0].pieces if all(any(_same_height(q, _middle(p)) for q in c.pieces) for c in own)
              ] if values else []
    starts.sort()
    if len(starts) < 2 or len(starts) < max(len(c.pieces) for c in values):
        return [cells]
    cuts = [0.0] + [y - 2 for y in starts[1:]] + [float("inf")]
    return [sorted(beside + [Cell(c.x0, c.y0, c.x1, c.y1, [p for p in c.pieces if low <= _middle(p) < high]) for c in own],
                   key=lambda c: c.x0) for low, high in zip(cuts, cuts[1:])]


def _bands(boxes, cells):
    """[(top, filled cells)] between two drawn lines, with the cells that began further up and reach into the band."""
    out = []
    for row in boxes:
        top = min(b[1] for b in row)
        middle = top + min(b[3] - b[1] for b in row) / 2
        out.append((top, sorted((c for c in cells if c.pieces and (c.y0 <= middle <= c.y1 or (c.x0, c.y0, c.x1, c.y1) in row)),
                                key=lambda c: c.x0)))
    tops = [top for top, _ in out] + [float("inf")]
    for c in cells:  # a column of values without lines between them, beside rows that are drawn apart
        reached = [i for i, (_, filled) in enumerate(out) if any(c is f for f in filled)]
        parts = [[p for p in c.pieces if tops[i] <= _middle(p) < tops[i + 1]] for i in reached]
        if len(reached) > 1 and all(parts) and all(_VALUE.match(p["text"]) for p in c.pieces):
            for i, part in zip(reached, parts):
                out[i] = (out[i][0], [Cell(c.x0, tops[i], c.x1, tops[i + 1], part) if f is c else f for f in out[i][1]])
    return [(top, filled) for top, filled in out if filled]


def _without_backgrounds(boxes, pieces, words):
    """Give a cell back its lines. A coloured background behind each line looks like a cell of its own.

    Such "cells" stand on each other beside an empty sliver that is as high as all of them. A real line would cut it too.
    """
    empty = lambda b: not any(b[0] <= (x0 + x1) / 2 <= b[2] and b[1] <= (y0 + y1) / 2 <= b[3] for x0, y0, x1, y1, _ in words)
    for s in [b for row in boxes for b in row if b[2] - b[0] < _SLIVER and empty(b)]:
        beside = [b for row in boxes for b in row if (abs(b[0] - s[2]) < 1 or abs(b[2] - s[0]) < 1) and b[3] - b[1] < s[3] - s[1] - 1
                  and s[1] - 1 < b[1] and b[3] < s[3] + 1]
        for first in [b for b in beside if abs(b[1] - s[1]) < 1]:
            stack = [b for b in beside if abs(b[0] - first[0]) < 1 and abs(b[2] - first[2]) < 1]
            if len(stack) > 1:
                whole = (first[0], s[1], first[2], s[3])
                boxes = [[whole if b == first else b for b in row if b == first or b not in stack] for row in boxes]
    boxes = [row for row in boxes if row]
    top, below = boxes[0] if boxes else [], [b for row in boxes[1:] for b in row]
    for a, b in zip(top, top[1:]):  # backgrounds that overlap cut a header cell in two: a line of text runs through this border
        crosses = any(p["x0"] < b[0] - 3 and p["x1"] > b[0] + 3 and a[1] <= _middle(p) <= a[3] for p in pieces)  # and no row below has it
        if crosses and a[1::2] == b[1::2] and any(abs(c[0] - a[0]) < 1 and abs(c[2] - b[2]) < 1 for c in below) and not any(
                abs(x - b[0]) < 1 for c in below for x in (c[0], c[2])):
            boxes[0] = [(a[0], a[1], b[2], b[3]) if c == a else c for c in boxes[0] if c != b]
    return boxes


def _same_columns(a, b):
    return len(a) == len(b) and all(abs(x - y) <= 3 for x, y in zip(a, b))


def _header_end(bands, first):
    """The number of the first row below the header, which starts at row `first`. Equal to `first` when there is none."""
    label, *values = [c.text for c in bands[first][1]]
    if len(values) > 3 and len(set(values)) == len(values) and not _VALUE.match(label) and all(map(_VALUE.match, values)):
        return first + 1  # "Viewing distance | 0 to 6m | 6 to 9m | ...": the first row says what the columns are for
    if any(map(_VALUE.match, [label, *values])):
        return first
    end = first + 1
    while end < len(bands) - 1:
        above, below = [c for _, cells in bands[first:end] for c in cells], bands[end][1]
        new = [c for c in below if not any(c is a for a in above)]
        divided = any(sum(a.above(c) for c in new) > 1 for a in above) and not any(_VALUE.match(c.text) for c in new)
        if not (any(below[0] is a for a in above) or divided or all(c.text[:1].islower() for c in new)):
            break
        end += 1
    return end


def read_table(boxes, pieces, words, before=None):
    """(rows, (columns, header), goes_on) of a drawn table, or None when the lines are a frame around text or part of a drawing.

    boxes: for every row its cells as (x0, y0, x1, y1). pieces: lines of text; words: (x0, y0, x1, y1, word).
    before: (columns, header) of the last table on the page before. A table that goes on from there has no header of its own.
    """
    boxes = _without_backgrounds([[b for b in row if b] for row in boxes], pieces, words)
    cells = [Cell(*b, []) for row in boxes for b in row]
    _cut_at_cells(pieces, words, cells)
    bands = _bands(boxes, cells)
    several = [i for i, (_, filled) in enumerate(bands) if len(filled) > 1]
    if len(several) < 2 or len(several) < 0.5 * len(bands):
        return None
    first = several[0]
    columns = sorted({round(x) for row in boxes for b in row for x in (b[0], b[2])})
    end = _header_end(bands, first)
    goes_on = bool(before) and _same_columns(before[0], columns) and (
        end == first or [c.text for c in bands[first][1]] != [c.text for c in before[1]][:len(bands[first][1])])
    rows, header = [], []
    if goes_on:
        header, end = before[1], first
    elif end > first:
        titles = [filled[0] for _, filled in bands[:first] if not _CAPTION.match(filled[0].text)]
        for c in titles + [c for _, filled in bands[first:end] for c in filled]:
            if not any(c is h for h in header):
                header.append(c)
    in_header = lambda c: any(c is h for h in header)
    names = lambda cell: HEADER_JOIN.join(h.text for h in header if h.above(cell))
    for top, filled in bands[:first]:  # one cell each: a title, or the rest of a cell that began on the page before
        rest = goes_on and filled[0].x0 > columns[0] + _SLIVER
        rows += [TableRow(top, filled, [names(filled[0])] if rest else [])] if not in_header(filled[0]) else []
    if end > first:
        lowest = [c for c in header if not any(d.y0 > c.y0 and c.above(d) for d in header)]
        lowest.sort(key=lambda c: c.x0)
        above = {id(c): [h for h in header if h is not c and h.above(c)] for c in lowest}
        rows.append(TableRow(bands[first][0], lowest, [" | ".join(HEADER_JOIN.join(h.text for h in above[id(c)] + [c]) for c in lowest)],
                             is_header=True, above=[h for cells in above.values() for h in cells]))
    group = ""
    for top, filled in bands[end:]:
        if len(filled) == 1:
            group = filled[0].text if len(filled[0].text) < 100 else ""
            rows.append(TableRow(top, filled, []))
            continue
        for part in _split(top, filled):
            part = [c for c in part if c.pieces]
            above = " | ".join(map(names, part)) if any(map(names, part)) else ""
            rows.append(TableRow(min(_middle(p) for c in part for p in c.pieces), part, [t for t in (group, above) if t]))
    return rows, (columns, header), goes_on


def left_out(pieces, rows):
    """The pieces of text inside the frame of a table that stand in none of its rows, for example in a gap between cells."""
    used = {p["line"] for row in rows for c in row.cells + row.above for p in c.pieces}
    return [p for p in pieces if p["line"] is not None and p["line"] not in used]
