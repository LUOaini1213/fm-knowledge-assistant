"""Answer a question by quoting the clause, word for word. No text is generated and no language model is needed.

With the search model, statements are ranked by meaning, words and the kind of quantity (meaning.py). Three outcomes:
"found" (best match), "candidates" (several fit) and "unsure" (the closest statements, marked as such).

Without the search model, or on documents without vectors, words decide alone:
1. Every statement (statements.py) gets a cover score: the share of the question's words that it contains. Rare words
   count more. Words that stand only in its lead-in, clause title or document title count less.
2. If the question asks for a kind of quantity ("how wide"), only statements with such a quantity can answer it.
3. Statements of the clauses that the keyword search ranks first get a small bonus.
4. The best statement of each clause is a candidate. The first is shown, and up to two more if they score nearly as
   well.
5. "Not sure" when even the first covers too little of the question, or when the search did not find its clause.
   The closest statements are then shown, marked as unsure. "Not found" only when no statement has a word of the question.

A document can be named in front of the question ("Fire Code: how wide must ...?"). Then only that document is searched.
"""
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from . import meaning
from .quantity import MEASURED, asked_kinds, asked_meaning, asked_parts, find_cells, find_quantities, given_kinds
from .search import search
from .statements import ADVICE, EXAMPLE, HEADER_JOIN, INTRODUCES, is_title

# Weights and limits of the word rules, chosen on 2026-12-24 with the development and tuning questions, before the test
# questions were scored. docs/quotes-by-words.md says how, and what happens when they are changed.
WEIGHTS = {"text": 1.0, "lead": 0.8, "heading": 0.6, "title": 0.5}
SEARCH_BONUS = 0.15    # for the clause the search ranks first; a half for the second, a third for the third, ...
QUANTITY_BONUS = 0.10  # for a sentence with a quantity, when the question does not show which kind it asks for
CLAUSES_SEARCHED = 8
MIN_COVER = 0.60       # a statement that covers less of the question does not answer it
SURE_COVER = 0.85      # needed when its clause is not among the clauses that the search found
CLOSE = 0.25           # other clauses within this distance of the best score are shown as well
MAX_QUOTES = 3
SECOND_PART = 0.12     # another list item is added if it covers at least this much more of the question

FOUND = "Best match. Read the clause before you use the value."
SEVERAL = "{} places may fit. Compare them."
UNSURE = "Not sure. These are the closest sentences; the answer may be among them."
NOT_FOUND = "Not found in these documents. Try other words."
NOT_ENGLISH = "The documents are in English. Please ask in English."
NOTE = "Conditions and exceptions in the clause still apply. Read the whole clause before you use the value."

# Words that carry no subject: function words and general verbs.
STOP = set("""a about above after all allowed also an and any apply applied applies are around as ask at be been before being
 below beside between beyond both by can carry carried carries carrying come conducted could count counts did do does done during each every fitted fixed for
 from get give given go had has have how if in installed into is it its keep kept least located made make makes many may might
 more most mounted much must near need needed needs next no not of off on one or other out over per performed permitted place placed
 positioned provide provided provides put reach require required requires s serve serves serving set sets shall should so take
 than that the their them then there these they this those to under until up use used uses using was were what when where which
 while who whose will with within without would you your""".split())
# These have no subject either, but they still count in the scores, which were tuned with them. They are only not named as missing.
NOT_NAMED = set("able anybody anyone everybody everyone i me mine my our ours us we somebody someone".split())
# Everyday words and the words that codes use for them.
EVERYDAY = {word: code for code, words in {
    "width": "wide wider widest", "height": "high higher highest tall tallest", "depth": "deep deeper deepest",
    "length": "long longer longest", "distance": "far", "thickness": "thick", "interval": "often frequently",
    "sound": "loud", "gradient": "steep steepest slope", "size": "big large", "maximum": "largest biggest",
    "minimum": "smallest lowest shortest", "staircase": "stair stairs", "vehicle": "truck lorry car cars",
    "refuse": "rubbish garbage trash", "residential": "flat flats apartment apartments dwelling dwellings", "lift": "elevator",
    "inspect": "check checks checked checking examine examines examined examining examination examinations",
    "persons": "people occupant occupants", "door": "doorway doorways", "toilet": "washroom washrooms restroom bathroom",
}.items() for word in words.split()}
# Words for the measure itself. The kind of quantity is checked separately, so a missing one is no sign of a bad match.
MEASURE_WORDS = "width height depth length distance thickness interval sound gradient size area minimum maximum number " \
                "dimension level share total amount rate frequency year month week day hour minute second metre millimetre"
# The measures that two quantities of the same kind can differ in. They are named when the quoted sentence lacks them.
DIMENSIONS = "width height depth thickness"
_HOW = re.compile(r"\bhow (?:bright|loud|warm|hot|cold|heavy|strong|hard|fast|soon|quickly|frequently)\b")
_ENDINGS = [("ations", 4), ("ation", 4), ("ating", 4), ("ated", 4), ("ates", 4), ("ate", 4), ("ments", 5), ("ment", 5),
            ("ions", 4), ("ion", 4), ("ings", 3), ("ing", 3), ("ies", 3), ("ied", 3), ("ed", 3), ("ly", 4), ("es", 3), ("s", 3)]
_WORD = re.compile(r"[a-z]+|\d+(?:[.:]\d+)*")
_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:sq ?m|m2|m²|mm|m|persons?)?\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)")
_ABBREVIATION = re.compile(r"\(([A-Z][A-Za-z&]{1,6}?)s?\)")
_DEFINITION = re.compile(r"[“\"]?([^“”\"]{2,80}?)[”\"]?,? (?:means?|refers? to|is defined as|shall mean)\b")


@lru_cache(maxsize=50000)
def stem(word):
    """Cut common endings: inspected, inspection, inspections -> inspect."""
    for ending, keep in _ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= keep and not word.endswith("ss"):
            word = word[:-len(ending)] + ("y" if ending in ("ies", "ied") else "")
            break
    if len(word) > 3 and word[-1] == "e":  # pipe, pipes -> pip
        word = word[:-1]
    return word[:-1] if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "sl" else word


def words(text):
    """[(stem, word as written)] of the words that carry the subject of a text."""
    text = _HOW.sub(" ", text.lower().replace(",", ""))  # "how bright" asks for a kind of quantity; that is checked apart
    return [(stem(EVERYDAY.get(w, w)), w) for w in _WORD.findall(text) if w not in STOP]


MEASURE = {stem(w) for w in MEASURE_WORDS.split()}
NAMED_MEASURE = {stem(w) for w in DIMENSIONS.split()}


def is_english_text(question):
    """False when the question holds letters of another script. Dropping them without a word would answer something else."""
    letters = [c for c in unicodedata.normalize("NFKC", question) if c.isalpha()]
    return all(unicodedata.name(c, "").startswith(("LATIN", "GREEK", "MICRO", "OHM")) for c in letters)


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
        introducing = {(s["doc_id"], s["clause"], words) for s in statements for _, words in s["lead"]}
        self.usable = np.array([self._usable(s) and not self._is_heading(s, introducing) for s in statements], dtype=bool)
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
        self.terms = {i: self.stems(m[1]) for i, s in enumerate(statements) if (m := _DEFINITION.match(s["text"]))}
        self._lists = {}
        for i, s in enumerate(statements):
            if s["kind"] == "sentence" and s["mark"] and s["lead"]:
                self._lists.setdefault(self._list_of(s), []).append(i)

    @staticmethod
    def _list_of(s):
        return s["doc_id"], s["clause"], str(s["lead"])

    def same_list(self, i):
        """The statements of the list that statement i belongs to; none when it is not a list item."""
        return self._lists.get(self._list_of(self.rows[i]), [])

    def stems(self, text):
        """Stems of a text, with the abbreviations in it written out."""
        out = {s for s, _ in words(text)}
        for w in re.findall(r"\b[A-Z][A-Za-z&]{1,7}\b", text):
            if sum(c.isupper() for c in w) > 1:
                out |= self.abbreviations.get(w.lower(), self.abbreviations.get(w.lower().removesuffix("s"), set()))
        return out

    @staticmethod
    def _usable(s):
        """Can this statement stand as an answer? Titles, captions, labels in drawings, questions and pure lead-ins cannot."""
        if not s["printed"] or s["kind"] in ("header", "label") or s["text"].endswith("?"):
            return False
        n_words, number = len(re.findall(r"[A-Za-z]{2,}", s["text"])), bool(re.search(r"\d", s["text"]))
        if INTRODUCES.search(s["text"]) and not number or re.match(r"(?:Figure|Diagram|Photo) \d", s["text"]):
            return False
        return s["kind"] == "row" or n_words >= 4 or (n_words >= 2 and number and bool(s["mark"]) and bool(s["lead"]))

    @staticmethod
    def _is_heading(s, introducing):
        """The title of its clause, or a title without a quantity above other statements. It names a subject only."""
        title = s["heading"].split(" > ")[-1].partition(" ")[2]
        own = re.sub(r"^[\d.]+\s", "", s["text"])  # "3.3.3. Condensate pipes" is the title "3.3.3 Condensate pipes"
        if s["kind"] == "sentence" and own in s["heading"]:  # also a part of a question that is printed above its answer
            return True
        return s["kind"] != "row" and is_title(s["text"]) and (
            (bool(title) and s["text"].startswith(title))
            or ((s["doc_id"], s["clause"], s["text"]) in introducing and not find_quantities(s["text"], MEASURED)))

    def defines(self, stems):
        """1 for every statement that defines the term with these stems (“Atrium” refers to ...), else 0."""
        out = np.zeros(len(self.rows))
        out[[i for i, term in self.terms.items() if stems and stems <= term]] = 1.0
        return out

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


_HOW_OFTEN = re.compile(
    r"\bhow (?:often|frequently|many times)\b(?:.*\b(?:be|get) (?:\w+ly )?(?P<passive>\w+)"           # "must the chute be cleaned"
    r"|.*\b(?:is|are) .*\b(?P<done>\w+ed)\W*$"                                                       # "is the chute cleaned?"
    r"|.*?\b(?:do|does|should|must|shall|can|may|need|have) (?:we|i|you|they|one|someone|somebody|people) "  # "do we have to clean"
    r"(?:(?:have|has|need|needs|ought) to |to )?(?:\w+ly )?(?P<active>\w+))", re.I)


def asked_action(question):
    """"How often must a chute be cleaned?" -> the stem of "cleaned". An interval for something else is no answer."""
    m = _HOW_OFTEN.search(question)
    return next((t for t, _ in words(m["passive"] or m["done"] or m["active"])), None) if m else None


def standing(s):
    """"advice" or "example" when the document itself says that these words are no requirement, else None.

    The Accessibility Code prints recommendations under "Advisory to clause ...", the guides print "Worked Example 2" or
    "(for illustration only)" above their examples.
    """
    titles = [words for _, words in s["lead"]] + [s["heading"].split(" > ")[-1].partition(" ")[2]]
    return "advice" if any(map(ADVICE.match, titles)) else "example" if any(map(EXAMPLE.match, titles)) else None


def table_header(s):
    """The header lines of a table row, as they stand above it."""
    return [words for mark, words in s["lead"] if not mark and " | " in words]


def answer_spans(s, kinds, given):
    """Where the asked quantity stands in the statement; None when it has no such quantity and so cannot answer."""
    if s["kind"] == "row":
        return find_cells(s["text"], kinds, given, table_header(s))
    spans = find_quantities(s["text"], kinds or MEASURED | {"number"})
    return spans if spans or not kinds else None


def named_document(index, question):
    """"Fire Code: how wide ...?" -> (ids of the documents with these words in their title, "how wide ...?").

    (None, question) when nothing stands in front of the question, or when it is not the name of a document.
    """
    if m := re.match(r"([^:?]{3,80}):\s+(\S.{2,})", question, re.S):
        named = {s for s, _ in words(m[1])}
        agencies = {doc: {s for s, _ in words(source.get("agency") or "")} for doc, source in index.sources.items()}
        docs = [doc for doc, title in index.statement_index.titles.items() if named and named <= title | agencies[doc]]
        if docs:
            return docs, m[2]
    return None, question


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
    """The clauses that answer the question, or the closest ones, marked as unsure. See the top of this module.

    {"status": found | candidates | unsure | not_found | not_english, "quotes": [...], "closest": [...], ...}.

    quotes: statements that answer the question. closest: the nearest ones when none of them is a clear match.
    """
    table, mode = index.statement_index, index.search_mode
    result = {"question": question, "status": "not_found", "message": NOT_FOUND, "note": NOTE, "quotes": [], "closest": [],
              "cover": 0.0, "only_in": [], "search": "keywords"}
    if not is_english_text(question):
        return {**result, "status": "not_english", "message": NOT_ENGLISH}
    if not docs:
        docs, question = named_document(index, question)
        result["only_in"] = [index.titles[doc] for doc in docs or []]
    if mode == "hybrid" and index.statement_vectors is not None:
        return _by_meaning(index, question, docs, {**result, "search": "meaning"})
    chunks = [index.row(i) for i, _, _ in search(index, question, k=CLAUSES_SEARCHED, mode=mode, docs=docs)]
    term = asked_meaning(question)
    scores = table.score(term or question, [(c["doc_id"], c["line_from"], c["line_to"]) for c in chunks])
    kinds, given = asked_kinds(question), re.findall(r"\d+(?:[.:]\d+)*", question.replace(",", ""))
    if term:
        scores.score += table.defines(set(scores.written))  # the sentence that defines the term comes first
    elif not kinds:
        scores.score += QUANTITY_BONUS * table.has_quantity
    allowed = table.usable & scores.matched
    if docs:
        allowed = allowed & sum((table.of_document[doc] for doc in docs if doc in table.of_document), np.zeros_like(allowed))
    action = asked_action(question)

    def best_statements(can_answer):
        """The statements of each clause that can answer, best first; the clauses with the best ones first."""
        per_clause = {}
        for i in np.argsort(-np.where(allowed, scores.score, -1.0), kind="stable")[:600]:
            if allowed[i] and can_answer(i):
                per_clause.setdefault(clause_key(table.rows[i]), []).append(int(i))
        return sorted(per_clause.values(), key=lambda found: -scores.score[found[0]])[:MAX_QUOTES]

    ranked = best_statements(lambda i: answer_spans(table.rows[i], kinds, given) is not None and standing(table.rows[i]) != "example"
                             and (action is None or scores.weight_in[action][i] > 0))
    ranked = [(found[0], with_second_part(table.rows, scores, found[0], found[1:])) for found in ranked]
    top, top_parts = ranked[0] if ranked else (None, [])
    result["cover"] = round(float(scores.cover_of(top_parts)), 3) if ranked else 0.0
    if not ranked or result["cover"] < (MIN_COVER if scores.searched[top] else SURE_COVER):
        # Show the closest statements as unsure. Fill up with those that lack the asked kind of quantity.
        shown = {clause_key(table.rows[best]) for best, _ in ranked}
        ranked += [(found[0], found[:1]) for found in best_statements(lambda i: True)
                   if clause_key(table.rows[found[0]]) not in shown]
        result["closest"] = [quotation(index, scores, parts) for _, parts in ranked[:MAX_QUOTES]]
        return {**result, "status": "unsure", "message": UNSURE} if ranked else result
    for best, parts in ranked:
        if scores.score[top] - scores.score[best] <= CLOSE:
            result["quotes"].append(answering(index, scores, parts, question, kinds, given))
    several = len(result["quotes"]) > 1
    result["status"] = "candidates" if several else "found"
    result["message"] = SEVERAL.format(len(result["quotes"])) if several else FOUND
    return result


def _by_meaning(index, question, docs, result):
    """The same result, with the statements ranked by meaning.py."""
    table, term = index.statement_index, asked_meaning(question)
    scores = table.score(term or question, [])
    if not scores.matched.any():
        return result
    kinds, given = asked_kinds(question), re.findall(r"\d+(?:[.:]\d+)*", question.replace(",", ""))
    wanted = kinds or (set() if term else given_kinds(question))
    ranking = meaning.rank(table, index.statement_vectors @ index.embed_query(question), scores.score,
                           lambda i: answer_spans(table.rows[i], wanted, given) is not None, docs)
    found = meaning.places(table, ranking, MAX_QUOTES)
    if not found:
        return result
    action, best = asked_action(question), dict(zip(ranking.ids.tolist(), ranking.score))
    sure = ranking.confidence >= meaning.SURE and (action is None or any(  # "how often ... cleaned": the word and an interval
        scores.weight_in[action][i] > 0 and answer_spans(table.rows[i], wanted, given) is not None for i in found[0]))
    result |= {"cover": round(float(scores.cover_of(found[0])), 3), "confidence": round(ranking.confidence, 3)}
    close = [parts for parts in found if max(best.values()) - max(best[i] for i in parts) <= meaning.CLOSE
             and standing(table.rows[parts[0]]) != "example"]  # an example is never given as the answer
    if not sure or not close:
        return {**result, "status": "unsure", "message": UNSURE, "closest": [quotation(index, scores, parts) for parts in found]}
    result["quotes"] = [answering(index, scores, parts, question, wanted, given, by_meaning=True) for parts in close]
    return {**result, "status": "candidates" if len(close) > 1 else "found",
            "message": SEVERAL.format(len(close)) if len(close) > 1 else FOUND}


# ---------- showing ----------
def quotation(index, scores, parts):
    """What the page shows for the statements `parts` of one clause."""
    rows = index.statement_index.rows
    marker = lambda s: s["mark"] if s["mark_printed"] or not s["mark"] else f"{s['mark']} …"  # not the first sentence of the item
    in_sentence = lambda t: any(scores.weight_in[t][i] >= WEIGHTS["text"] for i in parts)
    missing = [t for t in scores.written if (t not in MEASURE or t in NAMED_MEASURE) and not in_sentence(t)
               and scores.written[t] not in NOT_NAMED]
    around = [t for t in missing if any(scores.weight_in[t][i] for i in parts)]
    return {**reference(index, rows[parts[0]], [rows[i]["mark"] for i in parts[1:]]), "cover": round(float(scores.cover_of(parts)), 3),
            "lead": _lead(rows[parts[0]]), "standing": standing(rows[parts[0]]),
            "not_in_quote": [scores.written[t] for t in missing if t not in around],
            "only_around": [scores.written[t] for t in around],
            "sentences": [{**{k: rows[i][k] for k in ("text", "page", "kind")},
                           "mark": marker(rows[i]), "highlights": []} for i in parts]}


def answering(index, scores, parts, question, kinds, given, by_meaning=False):
    """A quotation that is shown as an answer: the asked quantity is marked, and what the quote lacks is named.

    Found by meaning, a quote can have few words of the question. Then that is said, instead of a list of all the others.
    """
    rows, q = index.statement_index.rows, quotation(index, scores, parts)
    for s, i in zip(q["sentences"], parts):
        s["highlights"] = answer_spans(rows[i], kinds, given) or []
    q["other_words"] = by_meaning and q["cover"] < MIN_COVER
    if q["other_words"]:
        q["not_in_quote"], q["only_around"] = [], []
    # "How often ... and how high ...?" asks for two kinds. Name the kind that the quote does not have.
    q["also_asked"] = [sorted(part) for part in (asked_parts(question) if asked_kinds(question) else [])
                       if all(answer_spans(rows[i], part, given) is None for i in parts)]
    q["beside"] = beside(index.statement_index, parts, kinds, given, q["standing"])
    return q


def beside(table, parts, kinds, given, stands):
    """What else the same item says about the same kind of value: "an accessway 1:15" next to "an access road 1:8.3".

    The sentence before comes with it, because it can name the subject. Next to advice it is what the clause itself requires.
    """
    first = table.rows[parts[0]]
    if not kinds or not first["clause"]:
        return []
    same = ("doc_id", "clause", "table") if stands == "advice" else ("doc_id", "clause", "table", "path")
    item = [i for i, s in enumerate(table.rows) if table.usable[i] and s["kind"] == "sentence" and all(s[k] == first[k] for k in same)
            and standing(s) == (None if stands == "advice" else stands)]
    wanted = [n for n, i in enumerate(item) if i not in parts and answer_spans(table.rows[i], kinds, given)][:MAX_QUOTES]
    before = [] if stands == "advice" else [n - 1 for n in wanted if n]
    found = [table.rows[item[n]] for n in sorted({*wanted, *before}) if item[n] not in parts]
    return [{k: s[k] for k in ("text", "page", "kind")} | {"mark": s["mark"] if s["mark_printed"] else ""} for s in found]


def place_in_clause(clause, path):
    """"9.7.2a.(3)", as the codes write it, but "3.15.20, item 1": "3.15.201" would read like another clause."""
    if not clause or not path:
        return clause
    return clause + path if clause[0].isdigit() and not path[0].isdigit() else f"{clause}, item {path.rstrip('.')}"


def reference(index, s, more=()):
    """Document, edition, clause number, heading and page of a statement. more: markers of other items of its list."""
    source = index.sources.get(s["doc_id"], {})
    clause = place_in_clause(s["clause"], "" if s["table"] else s["path"])
    clause += "".join(f", {mark}" for mark in more if clause and s["path"] and any(map(str.isalnum, mark)))
    place = f"{s['table']} (clause {s['clause']})" if s["table"] and clause else \
        s["table"] or (f"clause {clause}" if clause[:1].isdigit() else clause)
    title = source.get("title", s["doc_id"])
    number = re.match(r"(\d[\d.]*|Q\d+) ", s["heading"].split(" > ")[-1])  # "3.3.3" or "Q5" in a guide cited by page
    section = number[1] if number and not s["clause"] else ""
    place = place or (f"section {section}" if section[:1].isdigit() else section)
    return {"document": s["doc_id"], "title": title, "agency": source.get("agency"), "edition": source.get("edition"),
            "clause": s["clause"] or None, "clause_ref": s["table"] or clause or None, "table": s["table"] or None,
            "section": section or None,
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
    return [{"depth": len(re.findall(r"\w+", s["path"])), "mark": s["mark"] if s["mark_printed"] else "",
             **{k: s[k] for k in ("text", "kind", "page")}}
            for s in index.statement_index.rows if s["doc_id"] == document and wanted(s)]


KINDS = {"length": "a length", "frequency": "a frequency", "area": "an area", "volume": "a volume", "time": "a time", "percent": "a percentage",
         "temperature": "a temperature", "pressure": "a pressure", "flow": "a flow rate", "light": "a lighting level",
         "sound": "a sound level", "force": "a weight or force", "speed": "a speed", "power": "a power",
         "money": "an amount of money", "slope": "a slope", "count": "a number", "number": "a factor", "standard": "a standard"}


STANDING = {"advice": "Advice in the code, not a requirement.", "example": "An example in the guide, not a requirement."}


def as_text(result):
    """The result as plain lines for the command line."""
    out, sure = [result["message"]], bool(result["quotes"])
    shown = lambda text: text.replace(HEADER_JOIN, ": ")
    if result["only_in"]:
        out.append("Searched only in: " + "; ".join(result["only_in"]))
    for n, q in enumerate(result["quotes"] or result["closest"], start=1):
        out += ["", f"{n}. {q['reference']}"] + ([f"   {q['heading']}"] if q["heading"] else [])
        if q["standing"]:
            out.append("   " + STANDING[q["standing"]])
        out += [f"     {mark} {shown(text)}" for mark, text in q["lead"]]
        out += [f"   {'>' if sure else '?'} " + f"{s['mark']} {s['text']}".strip() for s in q["sentences"]]
        if sure and q["beside"]:
            out.append("   The clause itself requires:" if q["standing"] == "advice" else "   The same item also says:")
            out += ["     " + f"{s['mark']} {s['text']}".strip() for s in q["beside"]]
        if sure and q["also_asked"]:
            asked = "; ".join(" or ".join(KINDS[k] for k in part) for part in q["also_asked"])
            out.append("   Your question also asks for something that is not in this quote: " + asked)
        if sure and q["other_words"]:
            out.append("   Found by its meaning; the sentence uses other words than your question. Check that it is about the same thing.")
        if sure and q["not_in_quote"]:
            out.append("   In your question but not in this quote: " + ", ".join(q["not_in_quote"]))
        if sure and q["only_around"]:
            out.append("   Only in the heading or lead-in, not in the quoted sentence: " + ", ".join(q["only_around"]))
    return "\n".join(out + (["", result["note"]] if sure else []))
