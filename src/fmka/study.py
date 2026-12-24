"""Timing study: does the tool save time compared with the PDFs alone?

One person answers five questions with the PDFs only and five with the tool. The person is known only by a code
(P1, P2, ...). Every step is written to data/study/<code>.jsonl before the page moves on, and that file is all the
state there is: closing the page, or restarting the server, loses nothing.

python -m fmka.study check [questions.json]    checks a question file and says what is wrong with it
"""
import json
import os
import re
import sys
import time
import unicodedata
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import demo

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "study" / "questions.json"
PRACTICE = demo.FOLDER / "practice.json"
ANSWERS = ROOT / "data" / "study"
CAP_SECONDS = 240
PER_SET = 5
FIELDS = {"id", "set", "pair", "question_en", "question_zh", "expected_value", "accepted_values", "clause", "document",
          "pdf_page"}

# (condition, question set) for the first and the second half. Fixed on 2026-12-24, before anyone took part. P1 to P4
# cover every combination once, so neither set nor order favours the tool. P5 starts the list again.
ORDERS = [(("pdf", "A"), ("tool", "B")),
          (("tool", "A"), ("pdf", "B")),
          (("pdf", "B"), ("tool", "A")),
          (("tool", "B"), ("pdf", "A"))]
CODE = re.compile(r"P([1-9]\d?)")
TRIAL = "TRIAL"  # the two practice questions only, to see how the pages work; never part of the results


class QuestionFileError(ValueError):
    """The question file cannot be used; .problems lists why, one line each."""

    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


# ---------- questions ----------
def read_questions(path, documents, per_set=PER_SET, pages=None):
    """Read and check a question file. documents: known ids; pages: {document id: number of PDF pages}, if known."""
    try:
        rows = json.loads(Path(path).read_text(encoding="utf-8-sig"))  # Windows editors may add a byte order mark
    except OSError as exc:
        raise QuestionFileError([f"{Path(path).parent.name}/{Path(path).name} is missing (format: study/README.md)"]) from exc
    except ValueError as exc:
        raise QuestionFileError([f"{Path(path).name} is not valid JSON: {exc}"]) from exc
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise QuestionFileError(["the file must be a list of questions"])
    problems = []
    for n, r in enumerate(rows, start=1):
        name = f"question {n} ({r.get('id', 'no id')})"
        if missing := sorted(FIELDS - set(r)):
            problems.append(f"{name}: missing {', '.join(missing)}")
            continue
        if extra := sorted(set(r) - FIELDS):
            problems.append(f"{name}: unknown field {', '.join(extra)}")
        for key in ("id", "question_en", "question_zh", "expected_value", "clause", "document"):
            if not isinstance(r[key], str) or not r[key].strip():
                problems.append(f"{name}: {key} must be text")
        accepted = r["accepted_values"]
        if not isinstance(accepted, list) or not accepted or not all(isinstance(v, str) and v.strip() for v in accepted):
            problems.append(f"{name}: accepted_values must be a list of texts")
        elif plain_value(str(r["expected_value"])) not in [plain_value(v) for v in accepted]:
            problems.append(f"{name}: accepted_values must contain expected_value")
        if r["set"] not in ("A", "B"):
            problems.append(f"{name}: set must be A or B")
        document, page = str(r["document"]), r["pdf_page"]
        if document not in documents:
            problems.append(f"{name}: unknown document {document!r}")
        last = (pages or {}).get(document, page)
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            problems.append(f"{name}: pdf_page must be a page number")
        elif page > last:
            problems.append(f"{name}: pdf_page {page} is after the last page ({last})")
    if not problems:
        ids = [r["id"] for r in rows]
        if len(set(ids)) < len(ids):
            problems.append("two questions have the same id")
        pairs = {s: sorted(str(r["pair"]) for r in rows if r["set"] == s) for s in "AB"}
        if any(len(p) != per_set for p in pairs.values()):
            problems.append(f"set A has {len(pairs['A'])} and set B has {len(pairs['B'])} questions; each needs {per_set}")
        elif pairs["A"] != pairs["B"] or len(set(pairs["A"])) < per_set:
            problems.append("every pair needs exactly one question in set A and one in set B")
    if problems:
        raise QuestionFileError(problems)
    return sorted(rows, key=lambda r: (r["set"], str(r["pair"])))


@lru_cache(maxsize=1)
def cited_by_page():
    """Ids of the documents whose clause numbers the tool does not read. It shows their PDF page instead."""
    sources = [s for path in (ROOT / "sources.json", demo.SOURCES) for s in json.loads(path.read_text(encoding="utf-8"))]
    return {s["id"] for s in sources if not s.get("numbered")}


@lru_cache(maxsize=1)
def official_documents():
    """({document ids}, {document id: number of pages}) of the official documents; pages only for PDFs on this computer."""
    import pymupdf
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    pages = {}
    for s in sources:
        if (path := ROOT / "data" / "raw" / s["file"]).is_file():
            with pymupdf.open(path) as pdf:
                pages[s["id"]] = len(pdf)
    return {s["id"] for s in sources}, pages


def load_questions():
    """The ten questions that count. The person who runs the study supplies the file (study/README.md)."""
    documents, pages = official_documents()
    return read_questions(QUESTIONS, documents, pages=pages)


def load_practice():
    """One question about the fictional code for each half."""
    fictional = {s["id"] for s in json.loads(demo.SOURCES.read_text(encoding="utf-8"))}
    return read_questions(PRACTICE, fictional, per_set=1)


def plan(code, questions, practice):
    """The fixed steps of one person: in each half one practice question, then the five questions of the set."""
    m = CODE.fullmatch(code)
    if not m and code != TRIAL:
        raise ValueError("The participant code must be P1, P2, ... P99.")
    steps = []
    for half, (condition, letter) in enumerate(ORDERS[(int(m[1]) - 1) % len(ORDERS) if m else 0], start=1):
        for is_practice, rows in ((True, practice), (False, questions)):
            chosen = [r for r in rows if r["set"] == letter]
            steps += [{"half": half, "condition": condition, "practice": is_practice, "number": n, "of": len(chosen),
                       "question": r} for n, r in enumerate(chosen, start=1)]
    return steps


# ---------- right or wrong ----------
_LIMIT_WORDS = re.compile(r"^(?:onceevery|atleast|atmost|notlessthan|notmorethan|nolessthan|nomorethan|minimum|maximum|min\.?|max\.?|"
                          r"about|every|[≥≤><=~]+)+")


_SHORT = {short: re.compile(rf"(?<=\d)(?:{words})\b") for short, words in {
    "mm": "milli ?met(?:re|er)s?", "cm": "centi ?met(?:re|er)s?", "m": "met(?:re|er)s?", "l": "lit(?:re|er)s?",
    "%": "per ?cents?", "lux": "lx", "second": "seconds|secs?", "minute": "minutes|mins?", "hour": "hours|hrs?|h", "day": "days",
    "week": "weeks", "month": "months", "year": "years|yrs?"}.items()}
_LIMIT_AFTER = re.compile(r"(?<=.)(?:orless|ormore|max\.?)$")


def plain_value(text):
    """"At least 1,200 Millimetres." -> "1200mm": spelling differences that do not change the value are removed."""
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", unicodedata.normalize("NFKC", text).lower()).strip().rstrip(".")
    text = re.sub(r"(?<=\d)\s+", "", re.sub(r"(\d\.\d*?)0+(?!\d)", r"\1", text))   # 1.20 m -> 1.2m, 3.0 m -> 3.m
    text = re.sub(r"(?<=\d)\.(?!\d)", "", text)                                      # 3.m -> 3m
    for short, words in _SHORT.items():
        text = words.sub(short, text)
    text = _LIMIT_AFTER.sub("", re.sub(r"[\s,]", "", text))
    return _LIMIT_WORDS.sub("", text) or text


def value_is_right(typed, question):
    return plain_value(typed) in {plain_value(v) for v in question["accepted_values"]}


_PAGE = re.compile(r"(?:\bpdf\s*)?(?:\b(?:page|pg|p)\b\.?|第)\s*(\d+)\s*页?")


def clause_is_right(typed, question):
    """The clause number must match. "2.2.7a." is right for "2.2.7"; "2.2" is not.

    In a document whose clause numbers the tool does not read, the PDF page ("p. 141") is right as well, in both halves.
    Otherwise a person who types what the tool shows would be marked wrong, and only the tool would lose by it.
    """
    def place(text):
        """(clause number or "", PDF page or None) of "3.4.1", "Annex 3A", "p. 141" or "3.4.1, p. 141"."""
        text = unicodedata.normalize("NFKC", text).lower()
        page = _PAGE.search(text)
        rest = _PAGE.sub(" ", text)
        annex, found = re.search(r"(annex|appendix)\s*([\d.]*[a-z]?)\b", rest), re.search(r"\d+(?:\.\d+)*", rest)
        return annex[1][:5] + annex[2] if annex else found[0] if found else "", int(page[1]) if page else None
    (number, page), (right_number, right_page) = place(typed), place(question["clause"])
    if number and right_number:
        by_page = question["document"] in cited_by_page()
        return number == right_number or (by_page and page is None and number == str(question["pdf_page"]))
    if right_page is not None:  # the question file itself names a page: "p. 8"
        return right_page == (int(number) if number.isdigit() else page)
    return page == question["pdf_page"] and question["document"] in cited_by_page()


# ---------- one person's file ----------
def fingerprint(steps):
    """Tells two versions of the questions apart. accepted_values is left out: a spelling may be added at any time."""
    questions = [{k: v for k, v in s["question"].items() if k != "accepted_values"} for s in steps]
    return sha256(json.dumps(questions, sort_keys=True).encode()).hexdigest()[:16]


def read_events(path):
    """(events, number of lines that cannot be read). A power cut can leave half a line; the others still count."""
    events, broken = [], 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []:
        try:
            if line.strip():
                events.append(json.loads(line))
        except ValueError:
            broken += 1
    return events, broken


class Session:
    """The steps of one person, read from and written to their file."""

    def __init__(self, code, steps, folder=None, clock=time.time):
        self.code, self.steps, self.clock = code, steps, clock
        self.path = Path(folder or ANSWERS) / f"{code}.jsonl"
        self.events, _ = read_events(self.path)
        if self.events and self.events[0].get("questions") != fingerprint(steps):
            raise ValueError(f"The question files were changed after {code} started. Use a new participant code.")

    def _write(self, event, **data):
        """Append one line and force it to disk before anything else happens."""
        now = self.clock()
        entry = {"event": event, "at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now)), "t": round(now, 3), **data}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        cut_off = self.path.exists() and self.path.stat().st_size and not self.path.read_bytes().endswith(b"\n")
        with open(self.path, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n" * cut_off + json.dumps(entry, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self.events.append(entry)

    @property
    def started(self):
        return bool(self.events)

    def start(self, language):
        """Called once, after the person agreed to take part."""
        if not self.started:
            self._write("start", participant=self.code, agreed=True, language=language, questions=fingerprint(self.steps),
                        order=[f"{s['condition']} {s['question']['id']}" for s in self.steps])

    def _answers(self):
        return [e for e in self.events if e["event"] == "answer"]

    def _open(self):
        """The event of the question that is on the screen now, or None."""
        shown = [e for e in self.events if e["event"] == "shown"]
        return shown[-1] if len(shown) > len(self._answers()) else None

    def show_next(self):
        """Put the next question on the screen. Its clock starts here."""
        if self.started and not self._open() and len(self._answers()) < len(self.steps):
            step = self.steps[len(self._answers())]
            self._write("shown", question=step["question"]["id"], condition=step["condition"], half=step["half"],
                        practice=step["practice"])

    def answer(self, question_id, outcome, value="", clause=""):
        """Close the open question. The clock of this computer decides, not the one in the page."""
        shown = self._open()
        if not shown or shown["question"] != question_id:
            return  # sent twice, or from a second window
        seconds = self.clock() - shown["t"]
        if seconds >= CAP_SECONDS:
            outcome, seconds = "timed_out", CAP_SECONDS
        self._write("answer", question=question_id, condition=shown["condition"], half=shown["half"],
                    practice=shown["practice"], outcome=outcome, value=value.strip(), clause=clause.strip(),
                    seconds=round(seconds, 1), reopened=self._reopened(shown))

    def _reopened(self, shown):
        return sum(e["event"] == "reopened" and e["t"] >= shown["t"] for e in self.events)

    def resume(self):
        """The page was opened again. The clock of an open question kept running."""
        shown = self._open()
        if shown and self.clock() - shown["t"] < CAP_SECONDS:
            self._write("reopened", question=shown["question"])

    def state(self):
        """What the page shows now. Never contains the expected answer of a question that counts."""
        shown = self._open()
        if shown and self.clock() - shown["t"] >= CAP_SECONDS:  # the time ran out while the page was closed
            self.answer(shown["question"], "timed_out")
            shown = None
        done = self._answers()
        out = {"participant": self.code, "done": len(done) == len(self.steps), "cap": CAP_SECONDS, "open": bool(shown)}
        if done and not shown:
            out["last"] = done[-1]["outcome"]  # so that the page can say what happened to the question
        if done and done[-1]["practice"] and not shown:
            q = self.steps[len(done) - 1]["question"]
            out["practice_answer"] = {"value": q["expected_value"], "clause": q["clause"], "page": q["pdf_page"],
                                      "value_right": value_is_right(done[-1]["value"], q),
                                      "clause_right": clause_is_right(done[-1]["clause"], q)}
        if not out["done"]:
            step = self.steps[len(done)]
            out |= {k: step[k] for k in ("half", "condition", "practice", "number", "of")}
        if shown:
            out |= {"question": {k: step["question"][k] for k in ("id", "question_en", "question_zh")},
                    "elapsed": round(self.clock() - shown["t"], 1)}
        return out


# ---------- web ----------
router = APIRouter(prefix="/study/api")
_one_at_a_time = Lock()
Code = Annotated[str, Field(pattern=rf"^(?:{CODE.pattern}|{TRIAL})$")]


class StepIn(BaseModel):
    participant: Code


class StartIn(StepIn):
    language: Literal["en", "zh"] = "en"
    agreed: Literal[True]


class AnswerIn(StepIn):
    question: str = Field(..., max_length=100)
    outcome: Literal["answered", "gave_up", "timed_out"]
    value: str = Field("", max_length=200)
    clause: str = Field("", max_length=200)


def _run(code, action):
    """Read the person's file, do one thing, and return what the page shows next."""
    with _one_at_a_time:
        try:
            session = Session(code, plan(code, [] if code == TRIAL else load_questions(), load_practice()))
        except ValueError as exc:  # includes QuestionFileError
            raise HTTPException(409, str(exc)) from exc
        action(session)
        return session.state() if session.started else {"participant": code, "started": False}


@router.get("/setup")
def setup_ep():
    """Is the study ready? The page tells the person who runs it what is missing."""
    try:
        load_questions()
        return {"ready": True, "problems": []}
    except QuestionFileError as exc:
        return {"ready": False, "problems": exc.problems}


@router.get("/state")
def state_ep(participant: Code):
    return _run(participant, Session.resume)


@router.post("/start")
def start_ep(body: StartIn):
    if body.participant == TRIAL:  # a trial always starts from the beginning
        (ANSWERS / f"{TRIAL}.jsonl").unlink(missing_ok=True)
    return _run(body.participant, lambda s: s.start(body.language))


@router.post("/next")
def next_ep(body: StepIn):
    return _run(body.participant, Session.show_next)


@router.post("/answer")
def answer_ep(body: AnswerIn):
    return _run(body.participant, lambda s: s.answer(body.question, body.outcome, body.value, body.clause))


def main(argv):
    if argv[:1] != ["check"]:
        sys.exit(__doc__)
    path = Path(argv[1]) if len(argv) > 1 else QUESTIONS
    documents, pages = official_documents()
    try:
        rows = read_questions(path, documents, pages=pages)
    except QuestionFileError as exc:
        sys.exit("This question file cannot be used:\n" + "\n".join("  " + p for p in exc.problems))
    print(f"OK: {len(rows)} questions in {len(rows) // 2} pairs. Page numbers checked for {len(pages)} documents.")
    if by_page := [r["id"] for r in rows if r["document"] in cited_by_page() and not _PAGE.match(r["clause"].lower())]:
        print(f"Note on {', '.join(by_page)}: the tool shows this document by PDF page, not by clause number. The clause number "
              "and the PDF page both count as right.")


if __name__ == "__main__":
    main(sys.argv[1:])
