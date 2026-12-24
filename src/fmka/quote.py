"""Answer a question by quoting the clause, word for word. No text is generated and no language model is needed.

How a sentence is chosen:
1. Every statement (statements.py) gets a cover score: the share of the question's words that it contains. Rare words
   count more. Words that stand only in its lead-in, clause title or document title count less.
2. If the question asks for a kind of quantity ("how wide"), only statements with such a quantity can answer it.
3. Statements of the clauses that the hybrid search ranks first get a small bonus.
4. The best statement of each clause is a candidate. The first is shown, and up to two more if they score nearly as
   well.
5. "Not found" when even the first covers too little of the question, or when the search did not find its clause.
"""
import math
import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from .quantity import MEASURED, asked_kinds, find_cells, find_quantities
from .search import search

# Weights and limits, chosen on 2026-12-24 with the development and tuning questions, before the test questions were
# scored. docs/quoted-answers.md says how, and what happens when they are changed.
WEIGHTS = {"text": 1.0, "lead": 0.8, "heading": 0.6, "title": 0.5}
SEARCH_BONUS = 0.15    # for the clause the search ranks first; a half for the second, a third for the third, ...
QUANTITY_BONUS = 0.10  # for a sentence with a quantity, when the question does not show which kind it asks for
CLAUSES_SEARCHED = 8
MIN_COVER = 0.60       # a statement that covers less of the question does not answer it
SURE_COVER = 0.85      # needed when its clause is not among the clauses that the search found
CLOSE = 0.25           # other clauses within this distance of the best score are shown as well
MAX_QUOTES = 3
SECOND_PART = 0.12     # another list item is added if it covers at least this much more of the question

NOT_FOUND = "Not found in these documents."
NOTE = "Conditions and exceptions in the clause still apply. Read the whole clause before you use the value."

# Words that carry no subject: function words and general verbs.
STOP = set("""a about above after all allowed also an and any apply applied applies are around as ask at be been before being
 below beside between beyond both by can carry carries come could count counts did do does during each every fitted fixed for
 from get give given go had has have how if in installed into is it its keep kept least located made make makes many may might
 more most mounted much must near need needed needs next no not of off on one or other out over per permitted place placed
 positioned provide provided provides put reach require required requires s serve serves serving set sets shall should so take
 than that the their them then there these they this those to under until up use used uses using was were what when where which
 while who whose will with within without would you your""".split())
# Everyday words and the words that codes use for them.
EVERYDAY = {word: code for code, words in {
    "width": "wide wider widest", "height": "high higher highest tall tallest", "depth": "deep deeper deepest",
    "length": "long longer longest", "distance": "far", "thickness": "thick", "interval": "often frequently",
    "sound": "loud", "gradient": "steep steepest slope", "size": "big large", "maximum": "largest biggest",
    "minimum": "smallest lowest shortest", "staircase": "stair stairs", "vehicle": "truck lorry car cars",
    "refuse": "rubbish garbage trash", "residential": "flat flats apartment apartments dwelling dwellings", "lift": "elevator",
    "persons": "people occupant occupants", "door": "doorway doorways", "toilet": "washroom washrooms restroom bathroom",
}.items() for word in words.split()}
# Words for the measure itself. The kind of quantity is checked separately, so a missing one is no sign of a bad match.
MEASURE_WORDS = "width height depth length distance thickness interval sound gradient size area minimum maximum number " \
                "dimension level share total amount rate frequency year month week day hour minute second metre millimetre"
_ENDINGS = [("ations", 4), ("ation", 4), ("ating", 4), ("ated", 4), ("ates", 4), ("ate", 4), ("ments", 5), ("ment", 5),
            ("ions", 4), ("ion", 4), ("ings", 3), ("ing", 3), ("ies", 3), ("ied", 3), ("ed", 3), ("ly", 4), ("es", 3), ("s", 3)]
_WORD = re.compile(r"[a-z]+|\d+(?:[.:]\d+)*")
_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:sq ?m|m2|m²|mm|m|persons?)?\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)")
_ABBREVIATION = re.compile(r"\(([A-Z][A-Za-z&]{1,6}?)s?\)")


@lru_cache(maxsize=50000)
def stem(word):
    """Cut common endings: inspected, inspection, inspections -> inspect."""
    for ending, keep in _ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= keep and not word.endswith("ss"):
            word = word[:-len(ending)] + ("y" if ending in ("ies", "ied") else "")
            break
    if len(word) > 4 and word[-1] == "e":
        word = word[:-1]
    return word[:-1] if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "sl" else word


def words(text):
    """[(stem, word as written)] of the words that carry the subject of a text."""
    return [(stem(EVERYDAY.get(w, w)), w) for w in _WORD.findall(text.lower().replace(",", "")) if w not in STOP]


MEASURE = {stem(w) for w in MEASURE_WORDS.split()}


def read_abbreviations(texts):
    """{abbreviation: stems} as the documents define them: "Certificate of Conformity (CoC)"."""
    found = {}
    for text in texts:
        for m in _ABBREVIATION.finditer(text):
            before = re.findall(r"[A-Za-z]+", text[:m.start()])[-10:]
            for start in range(len(before) - 1, -1, -1):  # the shortest run of words with these initials
                run = before[start:]
                initials = {"".join(w[0] for w in run).lower(), "".join(w[0] for w in run if w.lower() not in STOP).lower()}
                if m[1].lower().replace("&", "") in initials:
                    found.setdefault(m[1].lower(), set()).update(s for s, _ in words(" ".join(run)))
                    break
    return found


class StatementIndex:
    """Word lists of all statements, for scoring them against a question."""

    def __init__(self, statements, titles):
        self.rows = statements
        self.abbreviations = read_abbreviations([s["text"] for s in statements])
        self.titles = {doc: self.stems(title) for doc, title in titles.items()}
        n = len(statements)
        documents = np.array([s["doc_id"] for s in statements], dtype=object)
        self.of_document = {doc: documents == doc for doc in titles}
        self.line_from = np.array([s["line_from"] for s in statements], dtype=int)
        self.line_to = np.array([s["line_to"] for s in statements], dtype=int)
        self.has_quantity = np.array([bool(find_quantities(s["text"], MEASURED)) for s in statements], dtype=float)
        self.usable = np.array([self._usable(s) for s in statements], dtype=bool)
        postings, count, self.ranges = {}, {}, []
        for i, s in enumerate(statements):
            seen = {}
            for part, text in (("heading", s["heading"]), ("lead", " ".join(w for _, w in s["lead"])), ("text", s["text"])):
                for t in self.stems(text):
                    seen[t] = WEIGHTS[part]
            for t, weight in seen.items():
                postings.setdefault(t, []).append((i, weight))
                count[t] = count.get(t, 0) + 1
            self.ranges += [(i, float(a), float(b)) for a, b in _RANGE.findall(s["text"].replace(",", ""))]
        self.postings = {t: (np.array([i for i, _ in p]), np.array([w for _, w in p])) for t, p in postings.items()}
        self.rarity = {t: math.log(1 + n / (1 + c)) for t, c in count.items()}
        self.unseen = math.log(1 + n)

    def stems(self, text):
        """Stems of a text, with the abbreviations in it written out."""
        out = {s for s, _ in words(text)}
        for w in re.findall(r"\b[A-Z][A-Za-z&]{1,7}\b", text):
            if sum(c.isupper() for c in w) > 1:
                out |= self.abbreviations.get(w.lower(), self.abbreviations.get(w.lower().removesuffix("s"), set()))
        return out

    @staticmethod
    def _usable(s):
        """Can this statement stand as an answer? Titles, captions, labels in drawings and pure lead-ins cannot."""
        if not s["printed"]:
            return False
        n_words, number = len(re.findall(r"[A-Za-z]{2,}", s["text"])), bool(re.search(r"\d", s["text"]))
        if s["text"].endswith(":") and not number or re.match(r"(?:Figure|Diagram|Photo) \d", s["text"]):
            return False
        return s["kind"] == "row" or n_words >= 4 or (n_words >= 2 and number and bool(s["mark"]) and bool(s["lead"]))

    def score(self, question, clause_hits):
        """Compare the question with every statement.

        clause_hits: [(doc_id, line_from, line_to)] of the clauses that the search found, best first.
        """
        n = len(self.rows)
        found, weight_in, written = np.zeros(n), {}, {}
        for t, word in words(question):
            written.setdefault(t, word)
        rarity = {t: self.rarity.get(t, self.unseen) for t in written}
        for t in written:
            x = np.zeros(n)
            for doc, title in self.titles.items():
                if t in title:
                    x[self.of_document[doc]] = WEIGHTS["title"]
            if t in self.postings:
                ids, weights = self.postings[t]
                x[ids] = weights
            if re.fullmatch(r"\d+(?:\.\d+)?", t):  # "900" is in the table row "701 sq m to 1,000 sq m"
                x[[i for i, low, high in self.ranges if low <= float(t) <= high]] = WEIGHTS["text"]
            found += rarity[t] * x
            weight_in[t] = x
        bonus, searched = np.zeros(n), np.zeros(n, dtype=bool)
        for rank, (doc, first, last) in enumerate(clause_hits, start=1):
            same = self.of_document[doc] & (self.line_from < last) & (self.line_to > first)
            bonus[same] = np.maximum(bonus[same], SEARCH_BONUS / rank)
            searched |= same
        return Scores(score=found / (sum(rarity.values()) or 1.0) + bonus, matched=found > 0, searched=searched,
                      weight_in=weight_in, rarity=rarity, written=written)


@dataclass
class Scores:
    """One number per statement (arrays) and what is known about each question word."""
    score: np.ndarray     # for ranking: the share of the question's words found, and the bonuses
    matched: np.ndarray   # is any word of the question in the statement?
    searched: np.ndarray  # did the search find the clause of this statement?
    weight_in: dict       # word -> its weight in every statement, 0 where it is missing
    rarity: dict
    written: dict         # word -> as typed

    def subject_words(self):
        return [t for t in self.written if t not in MEASURE]

    def words_in(self, i, at_least=0.01):
        return {t for t in self.subject_words() if self.weight_in[t][i] >= at_least}

    def cover_of(self, parts):
        """The share of the question's words in the statements that are quoted together.

        A missing word for the measure itself ("width") does not count, because the kind of quantity is checked anyway.
        In `score` it does count, so that the width is ranked before the height.
        """
        best = {t: max(self.weight_in[t][i] for i in parts) for t in self.written}
        asked = sum(self.rarity[t] for t, weight in best.items() if weight or t not in MEASURE)
        return sum(self.rarity[t] * weight for t, weight in best.items()) / (asked or 1.0)


# ---------- choosing ----------
def clause_key(s):
    """What counts as one candidate: a clause, or a page in a document without clause numbers."""
    return s["doc_id"], s["clause"] or s["page"]


_HOW_OFTEN = re.compile(r"\bhow (?:often|frequently)\b.*\b(?:be|get) (?:\w+ly )?(\w+)", re.I)


def asked_action(question):
    """"How often must a chute be cleaned?" -> the stem of "cleaned". An interval for something else is no answer."""
    m = _HOW_OFTEN.search(question)
    return next((t for t, _ in words(m[1])), None) if m else None


def answer_spans(s, kinds, given):
    """Where the asked quantity can stand in the statement; None when it has no such quantity."""
    if s["kind"] == "row":
        spans = find_cells(s["text"], kinds, given)
    else:
        spans = find_quantities(s["text"], kinds or MEASURED | {"number"})
    return spans if spans or not kinds else None


def with_second_part(rows, scores, best, others):
    """The best statement and up to two more items of the same list that answer another part of the question."""
    first, picked, have = rows[best], [best], scores.words_in(best)
    total = sum(scores.rarity[t] for t in scores.subject_words()) or 1.0
    for i in others:
        s = rows[i]
        same_list = s["kind"] == first["kind"] == "sentence" and s["mark"] and s["lead"] == first["lead"]
        if len(picked) < 3 and same_list and s["mark"] not in [rows[j]["mark"] for j in picked]:
            new = scores.words_in(i, WEIGHTS["text"]) - have
            if sum(scores.rarity[t] for t in new) >= SECOND_PART * total:
                picked.append(i)
                have |= new
    return sorted(picked)


def quote(index, question, docs=None):
    """{"status": found | candidates | not_found, "quotes": [...], ...}. The rules are at the top of this module."""
    table, mode = index.statement_index, index.search_mode
    chunks = [index.row(i) for i, _, _ in search(index, question, k=CLAUSES_SEARCHED, mode=mode, docs=docs)]
    scores = table.score(question, [(c["doc_id"], c["line_from"], c["line_to"]) for c in chunks])
    kinds, given = asked_kinds(question), re.findall(r"\d+(?:[.:]\d+)*", question.replace(",", ""))
    if not kinds:
        scores.score += QUANTITY_BONUS * table.has_quantity
    allowed = table.usable & scores.matched
    if docs:
        allowed = allowed & sum((table.of_document[doc] for doc in docs if doc in table.of_document), np.zeros_like(allowed))
    if action := asked_action(question):
        allowed = allowed & (scores.weight_in[action] > 0)

    per_clause = {}  # clause -> its statements that can answer, best first
    for i in np.argsort(-np.where(allowed, scores.score, -1.0), kind="stable")[:600]:
        if allowed[i] and answer_spans(table.rows[i], kinds, given) is not None:
            per_clause.setdefault(clause_key(table.rows[i]), []).append(int(i))
    ranked = sorted(per_clause.values(), key=lambda found: -scores.score[found[0]])[:MAX_QUOTES]

    result = {"question": question, "status": "not_found", "message": NOT_FOUND, "note": NOTE, "quotes": [],
              "search": "hybrid" if mode == "hybrid" else "keywords"}
    ranked = [(found[0], with_second_part(table.rows, scores, found[0], found[1:])) for found in ranked]
    top, top_parts = ranked[0] if ranked else (None, [])
    result["cover"] = round(float(scores.cover_of(top_parts)), 3) if ranked else 0.0
    if not ranked or result["cover"] < (MIN_COVER if scores.searched[top] else SURE_COVER):
        result["closest"] = [reference(index, table.rows[best]) for best, _ in ranked]
        return result
    for best, parts in ranked:
        if scores.score[top] - scores.score[best] <= CLOSE:
            missing = [scores.written[t] for t in scores.subject_words() if not any(scores.weight_in[t][i] for i in parts)]
            result["quotes"].append({
                **reference(index, table.rows[parts[0]]), "cover": round(float(scores.cover_of(parts)), 3),
                "lead": _lead(table.rows[parts[0]]), "not_in_quote": missing,
                "sentences": [{**{k: table.rows[i][k] for k in ("mark", "text", "page", "kind")},
                               "highlights": answer_spans(table.rows[i], kinds, given) or []} for i in parts]})
    several = len(result["quotes"]) > 1
    result["status"] = "candidates" if several else "found"
    result["message"] = f"{len(result['quotes'])} clauses fit. Compare them." if several else "One clause fits best."
    return result


# ---------- showing ----------
def place_in_clause(clause, path):
    """"9.7.2a.(3)", as the codes write it, but "3.15.20, item 1": "3.15.201" would read like another clause."""
    if not clause or not path:
        return clause
    return clause + path if clause[0].isdigit() and not path[0].isdigit() else f"{clause}, item {path.rstrip('.')}"


def reference(index, s):
    """Document, edition, clause number, heading and page of a statement."""
    source = index.sources.get(s["doc_id"], {})
    clause = place_in_clause(s["clause"], "" if s["table"] else s["path"])
    place = f"{s['table']} (clause {s['clause']})" if s["table"] and clause else \
        s["table"] or (f"clause {clause}" if clause[:1].isdigit() else clause)
    title = source.get("title", s["doc_id"])
    return {"document": s["doc_id"], "title": title, "agency": source.get("agency"), "edition": source.get("edition"),
            "clause": s["clause"] or None, "clause_ref": s["table"] or clause or None, "table": s["table"] or None,
            "heading": s["heading"] or None, "page": s["page"],
            "reference": ", ".join(x for x in (title, place, f"PDF page {s['page']}") if x)}


def _lead(s):
    """The words that introduce the statement, without the clause title, which is shown as the heading."""
    title = s["heading"].split(" > ")[-1].partition(" ")[2]
    return [[mark, text] for mark, text in s["lead"] if text and text != title]


def whole_clause(index, document, clause=None, page=None, table=None):
    """All statements of a clause (or of a table, or of a page without clause numbers) in reading order."""
    def wanted(s):
        return s["table"] == table if table else s["clause"] == clause if clause else not s["clause"] and s["page"] == page
    return [{"depth": len(re.findall(r"\w+", s["path"])), **{k: s[k] for k in ("mark", "text", "kind", "page")}}
            for s in index.statement_index.rows if s["doc_id"] == document and wanted(s)]


def as_text(result):
    """The result as plain lines for the command line."""
    out = [result["message"]]
    for n, q in enumerate(result["quotes"], start=1):
        out += ["", f"{n}. {q['reference']}"] + ([f"   {q['heading']}"] if q["heading"] else [])
        out += [f"     {mark} {text}" for mark, text in q["lead"]]
        out += ["   > " + f"{s['mark']} {s['text']}".strip() for s in q["sentences"]]
        if q["not_in_quote"]:
            out.append("   In your question but not in this quote: " + ", ".join(q["not_in_quote"]))
    return "\n".join(out + (["", result["note"]] if result["quotes"] else []))
