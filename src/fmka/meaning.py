"""Rank the statements of the documents by how close they are in meaning to a question.

Every statement has a vector, made by bge-small when the index is built. Its score is the sum of three signals:

    meaning (cosine of the two vectors) + WORDS * share of the question's words that it contains
                                        + KIND, if it has the kind of quantity that the question asks for

The best one is shown as an answer only when its confidence reaches SURE: its meaning, plus LEAD times the distance to the
best statement of any other document. A question that the documents do not answer often has near misses in several of them.

docs/match-by-meaning.md says what was compared, how the numbers were chosen, and how well they hold on questions that
they were not chosen on.
"""
from dataclasses import dataclass

import numpy as np

WORDS = 0.4
KIND = 0.1
CLOSE = 0.03   # a statement this close to the best one is as good: "several fit", or a second item of the same list
LEAD = 2.0
SURE = 0.97
POOL = 400     # statements whose kind of quantity is looked at; the rest is too far behind to come first
OF_EACH = 50   # of every document that are looked at in any case, for the distance to the other documents
MAX_ITEMS = 3  # of one list that are quoted together


def statement_text(statement, title):
    """What stands for a statement when meanings are compared: the document, the titles above it, its lead-in, its words.

    The cells of a table row are written behind the headers of their columns: "Gradient: 1:12; Maximum run (mm): 6000".
    """
    titles = [t for t in (part.partition(" ")[2] for part in statement["heading"].split(" > ")) if t]
    lead, body = [words for _, words in statement["lead"]], statement["text"]
    if statement["kind"] == "row":
        header = next((words for mark, words in reversed(statement["lead"]) if not mark and " | " in words), "")
        columns, cells = header.split(" | "), body.split(" | ")
        if len(columns) == len(cells):
            lead = [words for words in lead if words != header]
            body = "; ".join(f"{column}: {cell}" for column, cell in zip(columns, cells))
    lead = " ".join(lead)
    if titles and lead.startswith(titles[-1]):
        lead = lead[len(titles[-1]):].strip()
    return ". ".join(part for part in (title, *titles, lead[-300:], body) if part)


def pack(vectors):
    """Vectors as bytes for the database, two bytes per number. The ranking does not change by this."""
    return [v.tobytes() for v in np.asarray(vectors, dtype=np.float16)]


def unpack(blobs):
    return np.frombuffer(b"".join(blobs), dtype=np.float16).reshape(len(blobs), -1).astype(np.float32)


@dataclass
class Ranking:
    ids: np.ndarray      # statements, best first
    score: np.ndarray    # of these statements
    meaning: np.ndarray  # of these statements
    lead: float          # distance of the first one to the best statement of any other document

    @property
    def confidence(self):
        return float(self.meaning[0] + LEAD * self.lead) if len(self.ids) else 0.0


def rank(table, cosine, words, has_kind, docs=None):
    """Ranking of the statements that can be quoted.

    table: StatementIndex; cosine, words: one number per statement; has_kind(i): can statement i answer by its quantity?
    docs: only statements of these documents can come first. The lead is always taken over all other documents.
    """
    base = np.where(table.usable, cosine + WORDS * words, -np.inf)
    best = lambda values, n: np.argsort(-values, kind="stable")[:n]
    pool = [best(base, POOL)] + [best(np.where(of, base, -np.inf), POOL if doc in (docs or ()) else OF_EACH)
                                 for doc, of in table.of_document.items()]
    pool = np.unique(np.concatenate(pool))
    pool = pool[np.isfinite(base[pool])]
    if not len(pool):
        return Ranking(pool, base[pool], base[pool], 0.0)
    score = base[pool] + KIND * np.array([has_kind(i) for i in pool], dtype=float)
    own = np.isin([table.rows[i]["doc_id"] for i in pool], docs) if docs else np.ones(len(pool), dtype=bool)
    order = np.argsort(-np.where(own, score, -np.inf), kind="stable")[:int(own.sum())]
    if not len(order):
        return Ranking(pool[:0], score[:0], score[:0], 0.0)
    others = ~table.of_document[table.rows[pool[order[0]]]["doc_id"]][pool]
    lead = float(score[order[0]] - score[others].max()) if others.any() else float(score[order[0]])
    return Ranking(pool[order], score[order], cosine[pool[order]], lead)


def places(table, ranking, most):
    """[[statement, ...]]: the best places, each with up to MAX_ITEMS items of one list that are as good as its best one."""
    score, found, used = dict(zip(ranking.ids.tolist(), ranking.score)), [], set()
    for i in ranking.ids.tolist():
        if len(found) == most:
            break
        if i not in used:
            marks, parts = {table.rows[i]["mark"]}, [i]
            for j in sorted((j for j in table.same_list(i) if j in score), key=lambda j: -score[j]):
                if len(parts) < MAX_ITEMS and score[i] - score[j] <= CLOSE and table.rows[j]["mark"] not in marks and j not in used:
                    parts.append(j)
                    marks.add(table.rows[j]["mark"])
            used.update(parts)
            found.append(sorted(parts))
    return found

