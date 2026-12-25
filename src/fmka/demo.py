"""A small fictional code, so that a visitor and CI can run the whole path without the official documents.

The text is in code.txt and was written for this project. `python -m fmka.demo` draws site_offices.pdf from it again.
"""
import re
from functools import lru_cache
from pathlib import Path

import pymupdf

FOLDER = Path(__file__).parent / "demo_code"
SOURCES = FOLDER / "sources.json"
PDF = FOLDER / "site_offices.pdf"
BANNER = "FICTIONAL CODE - written to test software, not a real requirement"
LEFT, RIGHT, TOP, BOTTOM, SIZE = 60, 535, 90, 770, 10.5
MARKER = re.compile(r"(\(\d\)|[a-z]\.) (.*)")


@lru_cache(maxsize=1)
def corpus():
    from .index import Corpus
    return Corpus.from_pdfs(SOURCES, FOLDER)


class _Page:
    """Writes lines from top to bottom and starts a new page when one is full."""

    def __init__(self, doc):
        self.doc, self.y = doc, BOTTOM

    def line(self, pieces, bold=False, gap=0.0, size=SIZE):
        """pieces: [(x, words)] on the same line."""
        self.y += gap + size * 1.45
        if self.y > BOTTOM:
            self.page = self.doc.new_page(width=595, height=842)
            self.page.insert_text((LEFT, 50), BANNER, fontname="hebo", fontsize=8.5, color=(0.7, 0.1, 0.1))
            self.page.insert_text((RIGHT - 10, 810), str(len(self.doc)), fontname="helv", fontsize=9)
            self.y = TOP
        for x, words in pieces:
            self.page.insert_text((x, self.y), words, fontname="hebo" if bold else "helv", fontsize=size)

    def text(self, words, x, marker=None, marker_x=0.0, gap=5.0):
        """Wrapped text, with a list marker in front of the first line."""
        lines, current = [], ""
        for word in words.split():
            if pymupdf.get_text_length(f"{current} {word}", fontname="helv", fontsize=SIZE) > RIGHT - x:
                lines.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        for i, line in enumerate(lines + [current]):
            first = [(marker_x, marker)] if marker and i == 0 else []
            self.line(first + [(x, line)], gap=gap if i == 0 else 0)


def draw(path=PDF):
    """Set code.txt as a PDF with numbered clauses, lists, tables and a page header, like a real code."""
    doc = pymupdf.open()
    page, chapter = _Page(doc), 0
    page.line([(LEFT, "Fictional Code of Practice for")], bold=True, gap=140, size=20)
    page.line([(LEFT, "Site Offices and Temporary Works")], bold=True, size=20)
    page.line([(LEFT, "First edition, 2026")], gap=20, size=12)
    page.text("This document is fictional. It was written so that a search tool can be tried and tested without any "
              "official document. Do not use it to design, build or check anything.", LEFT, gap=30)
    for line in (FOLDER / "code.txt").read_text(encoding="utf-8").splitlines():
        marker = MARKER.match(line)
        if line.startswith("# "):
            chapter += 1
            page.y = BOTTOM  # a chapter starts on a new page
            page.line([(LEFT, "AMENDMENT HISTORY" if line == "# AMENDMENTS" else f"CHAPTER {chapter} {line[2:]}")], bold=True, size=14)
        elif re.match(r"\d\.\d", line):
            page.line([(LEFT, line)], bold=True, gap=12)
        elif line.startswith("| "):
            cells, columns = line[2:].split(" | "), (LEFT + 15, LEFT + 100, LEFT + 185) if chapter == 7 else (LEFT + 15, 240, 400)
            for i, x in enumerate(columns[:-1]):
                page.line([(x, cells[i])], gap=5 if i == 0 else -SIZE * 1.45)
            page.text(cells[-1], columns[-1], gap=-SIZE * 1.45)
        elif marker:
            deep = marker[1].startswith("(")
            page.text(marker[2], LEFT + (60 if deep else 35), marker[1], LEFT + (38 if deep else 15))
        elif line.startswith("TABLE"):
            page.line([(LEFT + 15, line)], bold=True, gap=10)
        else:  # two spaces in front: text that belongs to the list item above
            page.text(line, LEFT + 15 if line.startswith("  ") else LEFT)
    doc.set_metadata({"title": "Fictional Code of Practice for Site Offices and Temporary Works", "author": "",
                      "subject": BANNER, "creationDate": "D:20261224000000Z", "modDate": "D:20261224000000Z"})
    doc.save(path, garbage=4, deflate=True, no_new_id=True)
    return len(doc)


if __name__ == "__main__":
    print(f"{PDF.name}: {draw()} pages")
