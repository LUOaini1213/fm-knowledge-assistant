"""Measure the quoted answers (fmka/quote.py) on questions whose clause and value are known.

python eval/eval_quotes.py --split dev                         development questions, used to choose the rules
python eval/eval_quotes.py --split tuning                      the builder's own tuning questions, used for the rules too
python eval/eval_quotes.py --split test                        test questions: scored once, after the rules were fixed
python eval/eval_quotes.py --split hidden                      questions that the builder had not seen: scored once
python eval/eval_quotes.py --split test --after-fixes          once more after the faults of the first scoring were fixed
python eval/eval_quotes.py --questions my.jsonl --out my.json  any other file in one of the two question formats
python eval/eval_quotes.py --sensitivity                       development and tuning questions with every rule changed
python eval/eval_quotes.py --clauses                           counts right clauses in the saved results; scores nothing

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
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fmka import quote as rules  # noqa: E402
from fmka.quantity import UNITS, find_cells, find_quantities  # noqa: E402

RESULTS = ROOT / "eval" / "results"
QUESTIONS = ROOT / "eval" / "questions.jsonl"
TUNING = ROOT / "eval" / "questions_tuning.jsonl"
HIDDEN = ROOT / "eval" / "questions_hidden.jsonl"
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
    for document, place in gold:
        page = re.fullmatch(r"p(\d+)", place)
        shown = quotation["clause"] or ""
        if quotation["document"] == document and (
                quotation["page"] - int(page[1]) in (0, 1) if page else shown == place or shown.startswith(place + ".")):
            return True
    return False


def is_right(quotation, question):
    return clause_is_right(quotation, question["gold"]) and all(value_is_shown(v, quotation) for v in question["expect"])


def score_question(index, question):
    result = rules.quote(index, question["q"])
    quotes = result["quotes"]
    row = {"id": question["id"], "status": result["status"], "cover": result["cover"],
           **{name: [{"document": q["document"], "clause": q["clause_ref"], "page": q["page"]} for q in found]
              for name, found in (("shown", quotes), ("closest", result["closest"]))}}
    if question.get("unanswerable"):
        return {**row, "answerable": False, "not_found": not quotes}, quotes + result["closest"]
    right = [is_right(q, question) for q in quotes]
    return {**row, "answerable": True, "right": right, "closest_right": [is_right(q, question) for q in result["closest"]],
            "highlighted": bool(right) and right[0] and all(value_is_shown(v, quotes[0], True) for v in question["expect"])
            }, quotes + result["closest"]


def count(rows):
    """The counts that the README reports, each with its exact 95% interval."""
    answerable = [r for r in rows if r["answerable"]]
    others = [r for r in rows if not r["answerable"]]
    counts = {
        "first_right": (sum(r["right"][:1] == [True] for r in answerable), len(answerable)),
        "first_three_right": (sum(any(r["right"]) for r in answerable), len(answerable)),
        "wrong_first": (sum(r["right"][:1] == [False] for r in answerable), len(answerable)),
        "nothing_shown": (sum(not r["right"] for r in answerable), len(answerable)),
        "right_value_highlighted": (sum(r["highlighted"] for r in answerable), len(answerable)),
        # The right sentence is not quoted as the answer but stands in the list of closest clauses, marked as unsure.
        "only_among_closest": (sum(any(r["closest_right"]) for r in answerable), len(answerable)),
        "correct_not_found": (sum(r["not_found"] for r in others), len(others)),
    }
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
    for s in quotation["sentences"]:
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
    return all(re.sub(r"\s", "", cell) in before for mark, words in quotation["lead"] for cell in words.split(" | "))


# ---------- running ----------
def commit():
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "eval/eval_quotes.py"], cwd=ROOT,
                               capture_output=True, text=True, check=True).stdout.strip()
        return head + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def common_format(question):
    """A question of questions_hidden.jsonl in the format of questions.jsonl. Others are returned as they are."""
    if "q" in question:
        return question
    if not question["answerable"]:
        return {"id": question["id"], "q": question["question"], "gold": [], "expect": [], "unanswerable": True}
    sources = {s["id"]: s for s in json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))}
    place = question["clause"] if sources[question["document"]]["numbered"] else f"p{question['pdf_page']}"
    return {"id": question["id"], "q": question["question"], "gold": [[question["document"], place]], "expect": question["values"]}


def load_questions(split, path=None):
    path = Path(path) if path else {"tuning": TUNING, "hidden": HIDDEN}.get(split, QUESTIONS)
    rows = [common_format(json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if split in ("dev", "test"):
        rows = [r for r in rows if (r["id"] in DEV) == (split == "dev")]
    return rows, hashlib.sha256(path.read_text(encoding="utf-8").encode()).hexdigest()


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


VARIANTS = {"MIN_COVER": (0.5, 0.55, 0.65, 0.7), "SURE_COVER": (0.6, 0.75, 0.95), "SEARCH_BONUS": (0.0, 0.075, 0.3),
            "QUANTITY_BONUS": (0.0, 0.2), "CLOSE": (0.15, 0.35), "SECOND_PART": (0.06, 0.24)}


NAMES = {"firecode2023": "Fire Code", "accessibility2025": "Accessibility Code", "copeh2024": "Environmental Health Code",
         "lift_obc2024": "Lift maintenance contracts guide", "psi_owner2024": "Structural inspection, building owner's guide",
         "psi_engineer2024": "Structural inspection guidelines for engineers",
         "gm_maintainability_eb": "Green Mark Maintainability guide", "gm_energy": "Green Mark Energy guide"}


def sensitivity(index):
    """Counts on the development and tuning questions with the chosen rules, and with one rule changed at a time.

    The last row asks the same questions with the name of the right document in front ("Fire Code: ...").
    """
    hits = lru_cache(maxsize=None)(lambda question, k, mode, docs: rules_search(index, question, k=k, mode=mode, docs=docs))
    rules_search = rules.search
    rules.search = lambda index, question, k, mode, docs=None: hits(question, k, mode, tuple(docs) if docs else None)
    splits = {split: load_questions(split)[0] for split in ("dev", "tuning")}

    def counts():
        found = {split: count([score_question(index, q)[0] for q in questions]) for split, questions in splits.items()}
        return {split: {name: c["k"] for name, c in f.items()} for split, f in found.items()}
    rows = [{"rule": None, "value": None, **counts()}]
    for name, values in VARIANTS.items():
        chosen = getattr(rules, name)
        for value in values:
            setattr(rules, name, value)
            rows.append({"rule": name, "value": value, "chosen": chosen, **counts()})
            print(rows[-1], flush=True)
        setattr(rules, name, chosen)
    for questions in splits.values():
        questions[:] = [{**q, "q": f"{NAMES[q['gold'][0][0]]}: {q['q']}"} if q["gold"] else q for q in questions]
    rows.append({"rule": "document named", "value": True, "chosen": False, **counts()})
    print(rows[-1], flush=True)
    rules.search = rules_search
    return {"questions": {split: len(q) for split, q in splits.items()}, "rows": rows}


def right_clauses(split, after=""):
    """How often a quote came from a right clause or page, whatever its sentence. Counted from the saved result file."""
    gold = {q["id"]: q["gold"] for q in load_questions(split)[0]}
    saved = json.loads((RESULTS / f"quotes_{split}{after}.json").read_text(encoding="utf-8"))["rows"]

    def right(shown, places):  # the saved place is written as on the page: "1.4(a)", "Table 9.7.3a" or nothing
        number = re.match(r"(?:Table )?(\d+(?:\.\d+)+)", shown["clause"] or "")
        return clause_is_right({**shown, "clause": number[1] if number else None}, places)
    found = [[ok or right(shown, gold[r["id"]]) for shown, ok in zip(r["shown"], r["right"])] for r in saved if r["answerable"]]
    return {name: {"k": k, "n": len(found), **dict(zip(("low", "high"), (round(x, 3) for x in interval(k, len(found)))))}
            for name, k in (("first", sum(f[:1] == [True] for f in found)), ("first_three", sum(any(f) for f in found)))}


ONCE = ("test", "hidden")


def scored_once(split, path, after_fixes):
    """Where the result of a test set goes. Stops every scoring that could be used to fit the rules to its questions."""
    if split not in ONCE:
        if after_fixes:
            raise SystemExit("--after-fixes is only for the test and the hidden questions.")
        kept_apart = {q["q"] for s in ONCE for q in load_questions(s)[0]} if path else set()
        if kept_apart & {q["q"] for q in load_questions(None, path)[0]}:
            raise SystemExit("This file holds test or hidden questions. Use --split test or --split hidden.")
        return None
    first, again = RESULTS / f"quotes_{split}.json", RESULTS / f"quotes_{split}_after_fixes.json"
    if after_fixes and not first.exists():
        raise SystemExit(f"The {split} questions have not been scored yet. Leave out --after-fixes.")
    if (again if after_fixes else first).exists():
        raise SystemExit(f"The {split} questions were already scored; see {(again if after_fixes else first).name}. They are "
                         "scored once, so that no rule can be fitted to them. Use new questions with --questions.")
    return again if after_fixes else first


def write(report, out):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("written:", out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", choices=["dev", "tuning", "test", "hidden"])
    parser.add_argument("--after-fixes", action="store_true", help="second and last scoring of the test or hidden questions")
    parser.add_argument("--questions", help="another question file; needs --out")
    parser.add_argument("--out", help="where to write the result")
    parser.add_argument("--keywords", action="store_true", help="without the embedding model")
    parser.add_argument("--sensitivity", action="store_true", help="change one rule at a time; never uses the test questions")
    parser.add_argument("--clauses", action="store_true", help="count right clauses in the saved results")
    args = parser.parse_args(argv)
    if args.clauses:
        return write({f"{split}{after}": right_clauses(split, after) for split, after in (
            ("dev", ""), ("tuning", ""), *((s, a) for s in ONCE for a in ("", "_after_fixes")))}, RESULTS / "quotes_clauses.json")
    if args.sensitivity:
        from fmka.index import Index
        return write({"date": datetime.date.today().isoformat(), "commit": commit(), **sensitivity(Index())},
                     RESULTS / "quotes_sensitivity.json")
    if bool(args.split) == bool(args.questions) or (args.questions and not args.out):
        parser.error("give --split, or --questions together with --out")
    once = scored_once(args.split, args.questions, args.after_fixes)
    if once and (args.out or args.keywords):
        raise SystemExit("The test and hidden questions are scored once, with the hybrid search, into their own file.")
    out = once or (Path(args.out) if args.out else RESULTS / f"quotes_{args.split}{'_keywords' if args.keywords else ''}.json")
    questions, fingerprint = load_questions(args.split, args.questions)
    from fmka.index import Index
    index = Index()
    if args.keywords:
        index.search_mode = "bm25"
    report = {"date": datetime.date.today().isoformat(), "commit": commit(), "questions_sha256": fingerprint,
              **({"after_fixes": "The faults that the first scoring showed were known and fixed before this one."} if args.after_fixes else {}),
              "search": "hybrid" if index.search_mode == "hybrid" else "keywords",
              "rules": {name: getattr(rules, name) for name in ("WEIGHTS", "SEARCH_BONUS", "QUANTITY_BONUS",
                        "CLAUSES_SEARCHED", "MIN_COVER", "SURE_COVER", "CLOSE", "MAX_QUOTES", "SECOND_PART")},
              **evaluate(index, questions)}
    for name, c in report["counts"].items():
        print(f"{name:24s} {c['k']:3d} of {c['n']:3d}   95% interval {c['low']:.2f} to {c['high']:.2f}")
    print(f"quotes found word for word on the linked page: {report['word_for_word']['k']} of {report['word_for_word']['n']}")
    write(report, out)


if __name__ == "__main__":
    main()
