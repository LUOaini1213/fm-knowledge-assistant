"""Four checks of statements.py on the official documents; the result file holds counts and clause numbers only.

1. Places inside a clause ("9.7.2a.(3)") against the cross-references that the codes print themselves. The Fire Code and
   the Accessibility Code often point to a part of a clause: "Cl.2.2.13b.(7)(c)", "clause 6.5.3(a)". If the lists of a
   clause are read rightly, every such part exists under the same name.
2. Places that no code can have, such as "9.8.5f.(l)(b)": one place never has two list markers of the same style.
3. How many statements do not stand word for word in the plain text of their page. These are never quoted.
4. The chapter title above every clause against the table of contents of the same document.

python eval/check_statements.py     needs the official PDFs; writes eval/results/statements.json
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fmka.statements import CHAPTER, ROMAN, document_statements  # noqa: E402

PRINTED = {"firecode2023": re.compile(r"Cl\.\s?(\d+(?:\.\d+)+)([a-z]\.(?:\(\w{1,3}\)){0,4}|(?:\(\w{1,3}\)){1,4})"),
           "accessibility2025": re.compile(r"[Cc]lauses?\s(\d+(?:\.\d+)+)((?:\(\w{1,3}\)){1,3})")}


def compare(statements, pattern):
    """{references, found, missing}: distinct references to a part of a clause, and how many lead to such a part."""
    bare = lambda place: re.sub(r"[().\s]", "", place)
    places = {(s.clause, bare(s.path)) for s in statements if not s.table}
    printed = {(m[1], bare(m[2])) for s in statements for m in pattern.finditer(s.text)}
    missing = sorted(f"{clause} {place}" for clause, place in printed - places)
    return {"references": len(printed), "found": len(printed) - len(missing), "missing": missing}


def impossible(path):
    """Does the place have two markers of one style? "(h)(i)" is a roman number inside a letter, "(b)(a)" are two letters."""
    markers = [(re.sub(r"\w+", "1" if m[0].strip("().").isdigit() else "a", m[0]), m[0].strip("().")) for m in re.finditer(r"\(\w+\)|\w+[.)]", path)]
    letter, roman = (lambda t: len(t) == 1), ROMAN.__contains__
    return any(a == b and (a.strip("().") == "1" or not (letter(x) and roman(y) or roman(x) and letter(y)))
               for n, (b, y) in enumerate(markers) for a, x in markers[:n])


def contents_titles(path, last_page):
    """{chapter number: title} as the table of contents in the first pages prints them."""
    import pymupdf
    lines = [line.strip() for page in pymupdf.open(path).pages(0, last_page) for line in page.get_text().splitlines()]
    return {m[1] or m[2]: m[3].strip() for m in map(CHAPTER.match, lines) if m and m[3].strip()}


def compare_chapters(statements, contents):
    """{chapters, same_title, different}: is the title shown above the clauses of a chapter the one in the contents?"""
    plain = lambda title: re.sub(r"[^a-z0-9]", "", title.lower())
    shown = {}
    for s in statements:
        if m := re.match(r"(\d+) (.+)", s.heading.split(" > ")[0]):
            shown.setdefault(m[1], set()).add(plain(m[2]))
    different = sorted((n for n, title in contents.items() if shown.get(n) != {plain(title)}), key=int)
    return {"chapters": len(contents), "same_title": len(contents) - len(different), "different": different}


def main():
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    statements = {s["id"]: document_statements(s, ROOT / "data" / "raw") for s in sources}
    result = {"places": {doc: compare(statements[doc], pattern) for doc, pattern in PRINTED.items()},
              "impossible_places": {s["id"]: sorted({f"{r.clause} {r.path}, p{r.page}" for r in statements[s["id"]]
                                                     if r.kind in ("sentence", "row") and impossible(r.path)}) for s in sources if s["numbered"]},
              "chapter_titles": {s["id"]: compare_chapters(statements[s["id"]], contents) for s in sources
                                 if (contents := contents_titles(ROOT / "data" / "raw" / s["file"], s.get("skip_pages", 0)))},
              "statements": {doc: {"read": len(rows), "never_quoted": sum(not s.printed for s in rows)}
                             for doc, rows in statements.items()}}
    out = ROOT / "eval" / "results" / "statements.json"
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
