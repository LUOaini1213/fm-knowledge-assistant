"""Measure the quoted answers (fmka/quote.py) on questions whose clause and value are known.

python eval/eval_quotes.py --all                               the five development sets, with the search model and without it
python eval/eval_quotes.py --split dev2                        one of them
python eval/eval_quotes.py --final final.jsonl                 questions kept apart until the end: scored once, never again
python eval/eval_quotes.py --questions my.jsonl --out my.json  any other file in one of the two question formats
python eval/eval_quotes.py --version FOLDER --out old.json     what another checkout of this program, with the index that it built,
                                                               answers to all questions, judged by the scorer of this checkout

The development sets are dev, tuning, test, hidden and dev2. "test" and "hidden" were kept apart in the first round. Their
answers have been seen since, so they are development questions now. The first round's results are in results/first_round.
The questions of the second round that were kept apart are questions_final.jsonl. They were scored once, before any fix that
followed from them: results/quotes_final.json. results/quotes_final_after_fixes.json is a later scoring with --questions.

What counts as right: the quote shows one of the expected clauses, and every expected value stands in the quoted
sentence as a quantity (15% is not found in "15 mm"). A number in a list marker, clause number or page does not count.
A document without clause numbers is checked by PDF page; the next page counts too, because a gold page names the page
on which a passage starts.

The result files hold counts, clause numbers and pages. They never hold text of the documents.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fmka import quote as rules  # noqa: E402
from fmka.quantity import UNITS, find_cells, find_quantities  # noqa: E402
from fmka.statements import CELLS  # noqa: E402

RESULTS = ROOT / "eval" / "results"
QUESTIONS = ROOT / "eval" / "questions.jsonl"
TUNING = ROOT / "eval" / "questions_tuning.jsonl"
HIDDEN = ROOT / "eval" / "questions_hidden.jsonl"
DEV2 = ROOT / "eval" / "questions_dev2.jsonl"
KEPT_APART = ROOT / "eval" / "questions_final.jsonl"
SPLITS = ("dev", "tuning", "test", "hidden", "dev2")
DEV = {f"q{i:02d}" for i in range(1, 21)} | {f"u{i:02d}" for i in range(1, 5)}
SAME_UNIT = {spelling: unit for unit, spellings in {
    "mm": "millimetre millimetres", "m": "metre metres meter meters", "m2": "m² sqm squaremetre squaremetres", "m3": "m³",
    "hour": "hours hr hrs h", "minute": "minutes min mins", "second": "seconds sec secs s", "day": "days", "week": "weeks",
    "month": "months monthly", "year": "years yearly annually", "%": "percent", "°c": "ºc oc degc", "dba": "db(a) db",
    "person": "persons people occupants", "storey": "storeys", "lux": "lx", "l": "litre litres", "point": "points",
}.items() for spelling in spellings.split()}
WORDS = dict(zip("one two three four five six seven eight nine ten eleven twelve".split(), map(str, range(1, 13)))) | {
    "half": "0.5", "½": "0.5", "¼": "0.25", "¾": "0.75", "1/2": "0.5"}


def interval(k, n, level=0.95):
    """Exact (Clopper-Pearson) confidence interval of k out of n."""
    from scipy.stats import beta
    tail = (1 - level) / 2
    return (0.0 if k == 0 else float(beta.ppf(tail, k, n - k + 1)), 1.0 if k == n else float(beta.ppf(1 - tail, k + 1, n - k)))


# ---------- right or wrong ----------
def values_in(text):
    """{(number, unit)} in a piece of text; the unit is "" for a bare number."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    text = re.sub(r"\b1/2\b|[½¼¾]|\b(?:half(?: an?)?|" + "|".join(k for k in WORDS if k.isalpha() and k != "half") + r")\b",
                  lambda m: " " + WORDS.get(m[0].split()[0], m[0]) + " ", text)
    text = re.sub(r"(\d+(?:\.\d+)?)\s?(?:-|–|\bto\b|\band\b|\bor\b)\s?(\d+(?:\.\d+)?\s?([a-zµ°º%²³][\w°º%²³]*))", r"\1 \3 \2", text)
    found = set()
    for number, unit in re.findall(r"(\d+(?:\.\d+)?)[\s-]*([a-zµ°º%²³()][\w°º%²³()/]*)?(?:\s(?=metre))?", text):
        number = f"{float(number):g}"
        unit = unit.rstrip(")") if not unit.startswith("db(") else unit
        unit = "m2" if re.search(rf"{re.escape(number)}\s*(?:sq ?m|square met)", text) else unit
        found |= {(number, SAME_UNIT.get(unit, unit)), (number, "")}
    return found


def value_is_shown(expected, quotation, marked_only=False):
    """Does the expected value ("850 mm", "15%", "1:12", "SS 578") stand in the quoted sentence as a quantity?

    A value of several words or numbers ("1800 3425222", "1200 x 1200") also counts when it stands there as printed.
    marked_only: look only at the parts that the page highlights.
    """
    for s in quotation["sentences"]:
        spans = s["highlights"] if marked_only else find_quantities(s["text"], set(UNITS)) + (
            find_cells(s["text"], set()) if s["kind"] == "row" else [])
        pieces = [s["text"][a:b] for a, b in spans]
        if not re.search(r"\d|½", expected) or re.search(r"[A-Za-z]{2,} ?\d|:", expected):  # a word, a standard or a slope
            text = " ; ".join(pieces) if marked_only else s["text"]
            if re.search(rf"(?<!\w){re.escape(expected.lower())}(?!\w)", text.lower()):
                return True
            continue
        if " " in expected and len(re.findall(r"\d+", expected)) > 1 and not marked_only and re.search(
                rf"(?<!\w){re.escape(' '.join(expected.lower().split()))}(?!\w)", " ".join(s["text"].lower().split())):
            return True
        wanted = values_in(expected)
        wanted = {v for v in wanted if v[1]} or wanted
        shown = set().union(*map(values_in, pieces)) if pieces else set()
        if s["kind"] == "row":  # the unit of a column stands in its header: "Maximum run of ramp (mm)"
            header = " ".join(words for _, words in quotation["lead"]).lower()
            shown |= {(n, u) for n, unit in shown if not unit for _, u in wanted if re.search(rf"\b{re.escape(u)}", header)}
        if wanted <= shown:
            return True
    return False


def clause_is_right(quotation, gold):
    """One of the expected clauses (or a part of it), or the expected page of a document without clause numbers."""
    for document, place, *_ in gold:
        page = re.fullmatch(r"p(\d+)", place)
        shown = quotation["clause"] or ""
        if quotation["document"] == document and (
                quotation["page"] - int(page[1]) in (0, 1) if page else shown == place or shown.startswith((place + ".", place + ","))):
            return True
    return False


def is_right(quotation, question):
    """The right place, and in the quoted sentence every value that is expected there. A further place can print other values."""
    return any(clause_is_right(quotation, [place]) and all(value_is_shown(v, quotation) for v in (place[2:] or [question["expect"]])[0])
               for place in question["gold"])


def score_question(index, question):
    result = index.answers[question["q"]] if isinstance(index, Saved) else rules.quote(index, question["q"])
    quotes, on_page = result["quotes"], result["quotes"] or result["closest"]
    row = {"id": question["id"], "status": result["status"], "confidence": result.get("confidence"), "cover": result["cover"],
           **{name: [{"document": q["document"], "clause": q["clause_ref"], "page": q["page"]} for q in found]
              for name, found in (("shown", quotes), ("closest", result["closest"]))}}
    if question.get("unanswerable"):
        return {**row, "answerable": False, "not_found": not quotes}, on_page
    right = [is_right(q, question) for q in quotes]
    return {**row, "answerable": True, "right": right, "closest_right": [is_right(q, question) for q in result["closest"]],
            "first_clause_right": bool(on_page) and clause_is_right(on_page[0], question["gold"]),
            "highlighted": bool(right) and right[0] and all(value_is_shown(v, quotes[0], True) for v in question["expect"])
            }, on_page


def count(rows):
    """The counts that the README reports, each with its exact 95% interval."""
    answerable, others = [r for r in rows if r["answerable"]], [r for r in rows if not r["answerable"]]
    best_match = [r for r in rows if r["status"] == "found"]
    of_answerable = {
        # shown as an answer
        "first_right": lambda r: r["right"][:1] == [True],
        "first_three_right": lambda r: any(r["right"]),
        "first_clause_right": lambda r: bool(r["right"]) and r["first_clause_right"],
        "wrong_first": lambda r: r["right"][:1] == [False],
        "right_value_highlighted": lambda r: r["highlighted"],
        # not shown as an answer; the right sentence can still stand in the list of closest ones, marked as unsure
        "nothing_shown": lambda r: not r["right"],
        "only_among_closest": lambda r: any(r["closest_right"]),
        # what stands on the page, whether the tool is sure or not
        "top_sentence_right": lambda r: (r["right"] + r["closest_right"])[:1] == [True],
        "top_clause_right": lambda r: r["first_clause_right"],
        "right_on_page": lambda r: any(r["right"] + r["closest_right"])}
    counts = {name: (sum(map(bool, map(test, answerable))), len(answerable)) for name, test in of_answerable.items()}
    counts["best_match_right"] = (sum(r["answerable"] and r["right"][:1] == [True] for r in best_match), len(best_match))
    counts["correct_not_found"] = (sum(r["not_found"] for r in others), len(others))
    return {name: {"k": k, "n": n, **dict(zip(("low", "high"), (round(x, 3) for x in interval(k, n))))}
            for name, (k, n) in counts.items() if n}


# ---------- word for word ----------
@lru_cache(maxsize=None)
def plain_pages(path):
    """[(everything on the page, the page without running headers and page numbers)], both without spaces."""
    import pymupdf
    from fmka.parse import page_lines
    squeeze = lambda text: re.sub(r"\s", "", text)
    return [(squeeze(page.get_text()), squeeze("".join(lines))) for page, (_, lines) in zip(pymupdf.open(path), page_lines(path))]


def is_printed(quotation, source, raw):
    """Does every quoted sentence stand word for word on the PDF page that the link opens (or run on to the next)?"""
    pages = plain_pages(raw / source["file"])
    for s in quotation["sentences"] + quotation.get("beside", []):
        here, run_on = pages[s["page"] - 1][0], "".join(text for _, text in pages[s["page"] - 1:s["page"] + 1])
        for piece in s["text"].split(" | ") if s["kind"] == "row" else [s["text"]]:
            words = re.sub(r"\s", "", piece)
            if words not in here and words not in run_on:
                return False
        # The list marker must stand directly in front of the words, unless "(j) …" says that something is left out.
        if s["mark"] and not s["mark"].endswith("…") and re.sub(r"\s", "", s["mark"] + s["text"].split(" | ")[0])[:20] not in here:
            return False
    first = quotation["sentences"][0]["page"]
    before = "".join(text for pair in pages[max(0, first - 20):first + 1] for text in pair)  # a clause can be many pages long
    return all(re.sub(r"\s", "", cell) in before for mark, words in quotation["lead"] for cell in CELLS.split(words))


# ---------- running ----------
def commit():
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "eval/eval_quotes.py"], cwd=ROOT,
                               capture_output=True, text=True, check=True).stdout.strip()
        return head + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


_CLAUSE_NAME = re.compile(r"\d+(?:\.\d+)+|(?:Annex|Appendix) \w[\w.]*(?:, \d+(?:\.\d+)+)?")


def gold_places(question, numbered):
    """[[document, place]] of a question: the clause it names, or the PDF page in a document read without clause numbers.

    also_right lists further places as [document, "9.5.2b.(4)(c), p191"], [document, "Annex A item 15, p20"] or [document, "p148"],
    or as an object {"document", "clause", "pdf_page", "values"}. Values that differ from those of the question become a third part.
    """
    named = lambda p: (p["document"], f"{p['clause']}, p{p['pdf_page']}", p.get("values"))
    places = [named(question)] + [named(p) if isinstance(p, dict) else (*p, None) for p in question.get("also_right", [])]
    out = []
    for document, place, values in places:
        clause, page = _CLAUSE_NAME.match(place), re.search(r"\bp(\d+)$", place)
        out.append([document, clause[0] if clause and numbered[document] or not page else page[0]]
                   + ([values] if values and values != question["values"] else []))
    return out


def common_format(question):
    """A question of questions_hidden.jsonl, questions_dev2.jsonl or study/questions.json in the format of questions.jsonl."""
    if "q" in question:
        return question
    if "question_en" in question:  # the timing study
        question = {**question, "question": question["question_en"], "answerable": True, "values": [question["expected_value"]]}
    if not question["answerable"]:
        return {"id": question["id"], "q": question["question"], "gold": [], "expect": [], "unanswerable": True}
    numbered = {s["id"]: s["numbered"] for s in json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))}
    return {"id": question["id"], "q": question["question"], "gold": gold_places(question, numbered), "expect": question["values"]}


def load_questions(split, path=None):
    path = Path(path) if path else {"tuning": TUNING, "hidden": HIDDEN, "dev2": DEV2}.get(split, QUESTIONS)
    text = path.read_text(encoding="utf-8-sig")
    rows = json.loads(text) if path.suffix == ".json" else [json.loads(line) for line in text.splitlines() if line.strip()]
    rows = [common_format(row) for row in rows]
    if split in ("dev", "test"):
        rows = [r for r in rows if (r["id"] in DEV) == (split == "dev")]
    return rows, hashlib.sha256(text.encode()).hexdigest()


def evaluate(index, questions, raw=ROOT / "data" / "raw"):
    sources, rows, checked, printed = index.sources, [], 0, 0
    for question in questions:
        row, quotes = score_question(index, question)
        rows.append(row)
        for q in quotes:
            if (raw / str(sources[q["document"]].get("file"))).is_file():
                checked += 1
                printed += is_printed(q, sources[q["document"]], raw)
    return {"counts": count(rows), "word_for_word": {"k": printed, "n": checked}, "rows": rows}


# ---------- another version of the program ----------
class Saved:
    """The answers of another version, in the place of its index."""
    def __init__(self, folder, questions):
        ask = ("import json, sys; from fmka.index import Index; from fmka.quote import quote; ix = Index(); "
               "assert ix.search_mode == 'hybrid'; "
               "sys.stdout.buffer.write(json.dumps({q: quote(ix, q) for q in json.load(sys.stdin.buffer)}).encode())")
        run = subprocess.run([sys.executable, "-c", ask], input=json.dumps(questions).encode(), cwd=folder, capture_output=True, check=True,
                             env={**os.environ, "PYTHONPATH": str(Path(folder).resolve() / "src")})
        self.answers = json.loads(run.stdout)


def score_version(folder, out):
    """The counts of every set, and the single answers to the questions that were kept apart, for the pairs in the README."""
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=folder, capture_output=True, text=True, check=True).stdout.strip()
    sets = {split: load_questions(split)[0] for split in SPLITS} | {"final": load_questions(None, KEPT_APART)[0]}
    index = Saved(folder, sorted({q["q"] for questions in sets.values() for q in questions}))
    rows = {name: [score_question(index, q)[0] for q in questions] for name, questions in sets.items()}
    write({"date": datetime.date.today().isoformat(), "code": f"{head}, with the index that this version builds",
           "scorer": "eval/eval_quotes.py of the present version, so that all versions are judged in the same way",
           "counts": {name: count(r) for name, r in rows.items()}, "final_rows": rows["final"]}, out)


FINAL = RESULTS / "quotes_final.json"


def score_final(path):
    """Where the result of the questions goes that were kept apart. They are scored once, with committed code."""
    if FINAL.exists():
        raise SystemExit(f"The final questions were already scored; see {FINAL.name}. They are scored once, so that no rule can "
                         "be fitted to them. Use new questions with --questions.")
    if (commit() or "-dirty").endswith("-dirty"):
        raise SystemExit("Commit src/ and eval/ first: the result must name the code that it was scored with.")
    seen = {q["q"] for split in SPLITS for q in load_questions(split)[0]}
    if seen & {q["q"] for q in load_questions(None, path)[0]}:
        raise SystemExit("This file holds development questions. The final questions must be new.")
    return FINAL


def write(report, out):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("written:", out)


def score(index, questions, fingerprint, out):
    names = {"words": (rules, ("WEIGHTS", "SEARCH_BONUS", "QUANTITY_BONUS", "CLAUSES_SEARCHED", "MIN_COVER", "SURE_COVER", "CLOSE",
                               "MAX_QUOTES", "SECOND_PART")),
             "meaning": (rules.meaning, ("WORDS", "KIND", "CLOSE", "LEAD", "SURE", "MAX_ITEMS"))}
    report = {"date": datetime.date.today().isoformat(), "commit": commit(), "questions_sha256": fingerprint,
              "search": "meaning" if index.search_mode == "hybrid" else "keywords",
              "rules": {part: {name: getattr(module, name) for name in found} for part, (module, found) in names.items()},
              **evaluate(index, questions)}
    print(f"\n{out.name}")
    for name, c in report["counts"].items():
        print(f"{name:24s} {c['k']:3d} of {c['n']:3d}   95% interval {c['low']:.2f} to {c['high']:.2f}")
    print(f"quotes found word for word on the linked page: {report['word_for_word']['k']} of {report['word_for_word']['n']}")
    write(report, out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="all development sets, with the search model and without it")
    parser.add_argument("--split", choices=SPLITS)
    parser.add_argument("--final", help="the file of the questions that were kept apart; scored once")
    parser.add_argument("--questions", help="another question file; needs --out")
    parser.add_argument("--version", help="the folder of another checkout, with its index; needs --out")
    parser.add_argument("--out", help="where to write the result")
    parser.add_argument("--keywords", action="store_true", help="without the embedding model")
    args = parser.parse_args(argv)
    if [args.all, bool(args.split), bool(args.final), bool(args.questions), bool(args.version)].count(True) != 1 or (
            bool(args.questions or args.version) != bool(args.out)):
        parser.error("give one of --all, --split, --final, or --questions or --version together with --out")
    if args.final and args.keywords:
        parser.error("the final questions are scored once, with the search model")
    if args.version:
        return score_version(args.version, Path(args.out))
    out = score_final(args.final) if args.final else Path(args.out) if args.out else None
    from fmka.index import Index
    index = Index()
    if not args.keywords and index.search_mode != "hybrid":
        raise SystemExit("The search model cannot be loaded. Use --keywords to measure the search without it.")
    for mode in ("hybrid", "bm25") if args.all else ("bm25",) if args.keywords else ("hybrid",):
        index.search_mode = mode
        if out:
            score(index, *load_questions(None, args.final or args.questions), out)
            continue
        for split in SPLITS if args.all else (args.split,):
            score(index, *load_questions(split), RESULTS / f"quotes_{split}{'_keywords' if mode == 'bm25' else ''}.json")


if __name__ == "__main__":
    main()
