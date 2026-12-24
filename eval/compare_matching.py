"""Compare ways to match questions with statements, and choose the numbers in fmka/meaning.py by cross-validation.

python eval/compare_matching.py            compare and write eval/results/matching.json (needs the index and the search model)

The plan, written before the first run, stands in docs/match-by-meaning.md. All five development sets take part. One set is
left out at a time: the numbers are chosen on the other four and scored on the fifth, and the five results are put
together. Shares are taken over the everyday questions and over the older ones, and the two are averaged.

The result file holds counts and numbers. It never holds text of the documents.
"""
import datetime
import hashlib
import itertools
import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_quotes import RESULTS, ROOT, clause_is_right, commit, is_right, load_questions, write  # noqa: E402

from fmka import meaning, quote as rules  # noqa: E402
from fmka.index import QUERY_PREFIX, Index  # noqa: E402
from fmka.quantity import asked_kinds, asked_meaning, given_kinds  # noqa: E402

EVERYDAY, OLDER = ("hidden", "dev2"), ("dev", "tuning", "test")
SETS = OLDER + EVERYDAY
CACHE = ROOT / "data" / "processed"  # git ignores it: vectors come from the documents
POOL = 800
WORDS, KIND = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6), (0.0, 0.05, 0.1, 0.15, 0.2)
AIMS = (0.20, 0.18, 0.15, 0.10)  # at most this share of the questions without an answer may get one

plain = lambda s: {**s, "kind": "sentence"}  # a table row as its cells stand, without the headers in between
TEXTS = {
    "sentence": lambda s, title: s["text"],
    "clause title, lead-in, sentence": lambda s, title: meaning.statement_text(plain({**s, "heading": s["heading"].split(" > ")[-1]}), ""),
    "document, all titles, lead-in, sentence": lambda s, title: meaning.statement_text(plain(s), title),
    "the same, table cells behind their headers": meaning.statement_text}
CHOSEN_TEXT = list(TEXTS)[-1]


def vectors_of(index, name):
    """The statement vectors for one kind of text; the chosen kind stands in the index, the others are kept in data/processed."""
    if name == CHOSEN_TEXT:
        return index.statement_vectors
    texts = [TEXTS[name](s, index.titles[s["doc_id"]]) for s in index.statement_index.rows]
    path = CACHE / f"matching_{hashlib.sha256(json.dumps(texts).encode()).hexdigest()[:16]}.npy"
    if not path.exists():
        print("embedding", len(texts), "texts:", name, flush=True)
        np.save(path, index.model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False).astype(np.float16))
    return np.load(path).astype(np.float32)


def last_sentence(question):
    return [part for part in re.split(r"(?<=[.!?:])\s+", question.strip()) if part][-1]


class Question:
    """One question with the signals of the statements that can come first."""

    def __init__(self, index, question, group, cosines, words):
        table, q = index.statement_index, question["q"]
        self.row, self.group, self.table, self.index = question, group, table, index
        usable, pools = np.where(table.usable)[0], [np.argsort(-np.where(table.usable, words, -np.inf))[:POOL // 2]]
        for cosine in cosines.values():
            pools.append(usable[np.argsort(-(cosine + meaning.WORDS * words)[usable])[:POOL]])
        for of in table.of_document.values():  # for the distance to the other documents
            inside = usable[of[usable]]
            pools.append(inside[np.argsort(-(cosines[CHOSEN_TEXT, "whole"] + meaning.WORDS * words)[inside])[:meaning.OF_EACH]])
        self.ids = np.unique(np.concatenate(pools))
        self.cosine, self.words = {name: c[self.ids] for name, c in cosines.items()}, words[self.ids]
        kinds, given = asked_kinds(q), re.findall(r"\d+(?:[.:]\d+)*", q.replace(",", ""))
        has = lambda wanted: np.array([rules.answer_spans(table.rows[i], wanted, given) is not None for i in self.ids], dtype=float)
        self.kind_asked = has(kinds)
        self.kind = self.kind_asked if kinds or asked_meaning(q) else has(given_kinds(q))
        self.document = np.array([table.rows[i]["doc_id"] for i in self.ids], dtype=object)
        action = rules.asked_action(q)
        scores = table.score(q, []) if action else None
        self.has_action = (lambda parts: True) if action is None else (lambda parts: any(scores.weight_in[action][i] > 0 for i in parts))
        self._judged = {}

    def judge(self, parts):
        """(right clause and values, right clause) of the statements quoted together."""
        if self.row.get("unanswerable"):
            return False, False
        key = tuple(parts)
        if key not in self._judged:
            rows = [self.table.rows[i] for i in parts]
            q = {"document": rows[0]["doc_id"], "clause": rows[0]["clause"] or None, "page": rows[0]["page"], "lead": rows[0]["lead"],
                 "sentences": [{"text": r["text"], "kind": r["kind"], "highlights": []} for r in rows]}
            self._judged[key] = is_right(q, self.row), clause_is_right(q, self.row["gold"])
        return self._judged[key]

    def result(self, score, cosine):
        """What the page would show with these scores: the first places, their closeness, and how sure they are."""
        order = np.argsort(-score, kind="stable")
        others = self.document != self.document[order[0]]
        ranking = meaning.Ranking(self.ids[order], score[order], cosine[order], float(score[order[0]] - score[others].max()))
        found = meaning.places(self.table, ranking, rules.MAX_QUOTES)
        best = dict(zip(ranking.ids.tolist(), ranking.score))
        top = [max(best[i] for i in parts) for parts in found]
        judged = [self.judge(parts) for parts in found]
        first_clause = rules.clause_key(self.table.rows[found[0][0]])
        next_clause = next((s for i, s in zip(ranking.ids[:300].tolist(), ranking.score) if rules.clause_key(self.table.rows[i]) != first_clause), 0.0)
        return {"right": [r for r, _ in judged], "clause": judged[0][1], "near": [top[0] - t <= meaning.CLOSE for t in top],
                "score": float(ranking.score[0]), "meaning": float(ranking.meaning[0]), "lead": ranking.lead,
                "clause_lead": float(ranking.score[0] - next_clause), "action": self.has_action(found[0]), "sentences": len(found[0])}


def share(questions, hit, groups=(EVERYDAY, OLDER)):
    """The mean of the shares over the everyday and the older questions (over one of them when the other is left out)."""
    shares = [[hit(q) for q in questions if q.group in group and not q.row.get("unanswerable")] for group in groups]
    return float(np.mean([np.mean(s) for s in shares if s]))


# ---------- ranking ----------
def compare(questions, name, candidates):
    """Choose one candidate on four sets, score it on the fifth. candidates: {numbers: score(question) -> array}."""
    results = {numbers: {id(q): q.result(*scores(q)) for q in questions} for numbers, scores in candidates.items()}
    measures = (lambda r: r["right"][0], lambda r: any(r["right"]), lambda r: r["clause"])
    value = lambda numbers, some: tuple(round(share(some, lambda q: m(results[numbers][id(q)])), 6) for m in measures)
    left_out, chosen = {}, {}
    for group in SETS:
        chosen[group] = max(results, key=lambda numbers: value(numbers, [q for q in questions if q.group != group]))
        left_out |= {id(q): results[chosen[group]][id(q)] for q in questions if q.group == group}
    best = max(results, key=lambda numbers: value(numbers, questions))
    of = lambda found, m, group: round(share(questions, lambda q: m(found[id(q)]), (group,)), 4)
    counts = lambda found: {s: sum(found[id(q)]["right"][0] for q in questions if q.group == s) for s in SETS}
    row = {"candidate": name, "numbers_tried": len(candidates), "chosen": best, "chosen_without": chosen,
           "left_out": {"first_right": round(share(questions, lambda q: measures[0](left_out[id(q)])), 4),
                        "first_three_right": round(share(questions, lambda q: measures[1](left_out[id(q)])), 4),
                        "first_clause": round(share(questions, lambda q: measures[2](left_out[id(q)])), 4),
                        "first_right_everyday": of(left_out, measures[0], EVERYDAY), "first_right_older": of(left_out, measures[0], OLDER),
                        "first_right_by_set": counts(left_out)},
           "all_sets": {"first_right": value(best, questions)[0], "first_right_by_set": counts(results[best])}}
    print(f"{name[:70]:70s} left out {row['left_out']['first_right']:.3f} (everyday {row['left_out']['first_right_everyday']:.3f})  chosen {best}", flush=True)
    return row


def ranks(values):
    out = np.empty(len(values))
    out[np.argsort(-values, kind="stable")] = np.arange(1, len(values) + 1)
    return out


def ranking_candidates():
    grid = {(w, k): (lambda q, c, w=w, k=k: (c + w * q.words + k * q.kind, c)) for w, k in itertools.product(WORDS, KIND)}
    weighted = lambda text, asked="whole": {f"words {w}, kind {k}": (lambda q, f=f: f(q, q.cosine[text, asked])) for (w, k), f in grid.items()}
    c = (CHOSEN_TEXT, "whole")
    only = {"words only, kind as a condition": {"-": lambda q: (q.words + q.kind_asked, q.cosine[c])},
            "meaning only": {"-": lambda q: (q.cosine[c], q.cosine[c])},
            "meaning and words": {f"words {w}": (lambda q, w=w: (q.cosine[c] + w * q.words, q.cosine[c])) for w in WORDS},
            "rank fusion of meaning and words, with kind": {
                f"words {w}, kind {k}": (lambda q, w=w, k=k: (1 / (60 + ranks(q.cosine[c])) + w / (60 + ranks(q.words)) + k / 10 * q.kind, q.cosine[c]))
                for w, k in itertools.product((0.5, 1.0, 2.0), KIND)},
            "weighted sum, only kinds that the question asks for": {
                f"words {w}, kind {k}": (lambda q, w=w, k=k: (q.cosine[c] + w * q.words + k * q.kind_asked, q.cosine[c]))
                for w, k in itertools.product(WORDS, KIND)},
            "weighted sum": weighted(CHOSEN_TEXT)}
    texts = {f"weighted sum; text: {name}": weighted(name) for name in list(TEXTS)[:-1]}
    return only | texts | {"weighted sum; better of the whole question and its last sentence": weighted(CHOSEN_TEXT, "last or whole")}


# ---------- when to be sure ----------
def confidences(results):
    """{name: one number per question}; the actions of "how often must X be cleaned?" are a condition in all of them."""
    column = lambda key: np.array([r[key] for r in results], dtype=float)
    never = -9.0 * (1 - column("action"))
    out = {"score": column("score"), "score + 2 x distance to the next clause": column("score") + 2 * column("clause_lead")}
    out |= {f"score + {n} x lead over other documents": column("score") + n * column("lead") for n in (1, 2, 3)}
    out |= {f"meaning + {n} x lead over other documents": column("meaning") + n * column("lead") for n in (1, 2, 3, 4)}
    return {name: values + never for name, values in out.items()}


def limit(confidence, answerable, everyday, inside, aim):
    """The lowest limit that keeps the questions without an answer below the aim, on the everyday ones alone and on all."""
    for value in np.unique(np.round(confidence[inside], 4)):
        if all((group & ~answerable & (confidence >= value)).sum() <= aim * (group & ~answerable).sum() for group in (inside & everyday, inside)):
            return float(value)
    return float("inf")


def logistic(columns, right, everyday, inside):
    """Estimated chance that the first statement is right, from several signals; fitted on the given questions."""
    from sklearn.linear_model import LogisticRegression
    weight = np.zeros(len(right))
    for group in (inside & everyday, inside & ~everyday):
        if group.any():
            weight[group] = 0.5 / group.sum()
    mean, spread = columns[inside].mean(axis=0), columns[inside].std(axis=0)
    model = LogisticRegression(max_iter=1000).fit((columns[inside] - mean) / spread, right[inside], sample_weight=weight[inside] * inside.sum())
    return model.predict_proba((columns - mean) / spread)[:, 1]


def share_of(groups):
    """The mean over the two groups of the share of the questions that get the right answer."""
    return float(np.mean([(c["best_match_right"] + c["several_with_right"]) / c["answerable"] for c in groups]))


def sureness(questions):
    results = [q.result(q.cosine[CHOSEN_TEXT, "whole"] + meaning.WORDS * q.words + meaning.KIND * q.kind, q.cosine[CHOSEN_TEXT, "whole"]) for q in questions]
    group = np.array([q.group for q in questions])
    everyday, answerable = np.isin(group, EVERYDAY), np.array([not q.row.get("unanswerable") for q in questions])
    first = np.array([r["right"][0] for r in results])
    near = np.array([sum(r["near"]) > 1 for r in results])
    any_near = np.array([any(ok for ok, close in zip(r["right"], r["near"]) if close) for r in results])
    any_three = np.array([any(r["right"]) for r in results])
    columns = np.array([[r["score"], r["lead"], r["clause_lead"], r["action"]] for r in results], dtype=float)
    everything = np.ones(len(questions), dtype=bool)

    def summary(sure, some):
        alone, several, no_answer = sure & ~near & some, sure & near & some, ~answerable & some
        return {"best_match": int(alone.sum()), "best_match_right": int(first[alone].sum()), "several": int(several.sum()),
                "several_with_right": int(any_near[several].sum()), "unsure": int((~sure & some).sum()),
                "unsure_with_right": int((any_three & ~sure & some).sum()), "first_shown_right": int((first & sure & some).sum()),
                "answerable": int((answerable & some).sum()), "no_answer": int(no_answer.sum()), "no_answer_shown": int((sure & no_answer).sum())}
    fixed, rows = confidences(results), []
    candidates = {name: (lambda inside, v=v: v) for name, v in fixed.items()}
    candidates["logistic regression on score, both distances and action"] = lambda inside: logistic(columns, first, everyday, inside)
    for (name, confidence), aim in itertools.product(candidates.items(), AIMS):
        sure, limits = np.zeros(len(questions), dtype=bool), {}
        for s in SETS:
            inside = group != s
            value = confidence(inside)
            limits[s] = limit(value, answerable, everyday, inside, aim)
            sure |= ~inside & (value >= limits[s])
        value = confidence(everything)
        final = limit(value, answerable, everyday, everything, aim)
        rows.append({"confidence": name, "aim": aim, "limits_without": limits, "limit": final,
                     "left_out": {"everyday": summary(sure, everyday), "all": summary(sure, everything),
                                  **{s: summary(sure, group == s) for s in SETS}},
                     "all_sets": {"everyday": summary(value >= final, everyday), "all": summary(value >= final, everything)}})
        e, a = rows[-1]["left_out"]["everyday"], rows[-1]["left_out"]["all"]
        text = lambda c: (f"best {c['best_match_right']}/{c['best_match']} several {c['several_with_right']}/{c['several']} "
                          f"no answer {c['no_answer_shown']}/{c['no_answer']} right {c['best_match_right'] + c['several_with_right']}")
        rows[-1]["left_out"]["right_shown"] = round(share_of([e, {k: a[k] - e[k] for k in a}]), 4)
        print(f"{name[:46]:46s} {aim}  everyday: {text(e)}   all: {text(a)}   right shown {rows[-1]['left_out']['right_shown']:.3f} limit {final:.3f}", flush=True)
    return rows


def main():
    index = Index()
    table, sets = index.statement_index, {s: load_questions(s) for s in SETS}
    asked = [(s, q) for s in SETS for q in sets[s][0]]
    encode = lambda texts: index.model.encode([QUERY_PREFIX + t for t in texts], normalize_embeddings=True)
    whole, last = encode([q["q"] for _, q in asked]), encode([last_sentence(q["q"]) for _, q in asked])
    cosine = {name: whole @ vectors_of(index, name).T for name in TEXTS}
    at_least = np.maximum(cosine[CHOSEN_TEXT], last @ index.statement_vectors.T)
    questions = []
    for n, (s, q) in enumerate(asked):
        words = table.score(asked_meaning(q["q"]) or q["q"], []).score
        questions.append(Question(index, q, s, {(name, "whole"): c[n] for name, c in cosine.items()} | {(CHOSEN_TEXT, "last or whole"): at_least[n]}, words))
    print(len(questions), "questions", flush=True)
    ranking = [compare(questions, name, candidates) for name, candidates in ranking_candidates().items()]
    close = []
    for value in (0.0, 0.01, 0.03, 0.05, 0.08):
        chosen, meaning.CLOSE = meaning.CLOSE, value
        found = {id(q): q.result(q.cosine[CHOSEN_TEXT, "whole"] + meaning.WORDS * q.words + meaning.KIND * q.kind, q.cosine[CHOSEN_TEXT, "whole"]) for q in questions}
        meaning.CLOSE = chosen
        close.append({"close": value, "first_right": round(share(questions, lambda q: found[id(q)]["right"][0]), 4),
                      "first_three_right": round(share(questions, lambda q: any(found[id(q)]["right"])), 4),
                      "sentences_in_first_quote": round(float(np.mean([r["sentences"] for r in found.values()])), 3)})
        print(close[-1], flush=True)
    write({"date": datetime.date.today().isoformat(), "commit": commit(),
           "questions": {s: {"answerable": sum(not q.get("unanswerable") for q in rows), "no_answer": sum(bool(q.get("unanswerable")) for q in rows),
                             "sha256": digest} for s, (rows, digest) in sets.items()},
           "rules": {name: getattr(meaning, name) for name in ("WORDS", "KIND", "CLOSE", "LEAD", "SURE")},
           "ranking": ranking, "close": close, "sureness": sureness(questions)}, RESULTS / "matching.json")


if __name__ == "__main__":
    main()
