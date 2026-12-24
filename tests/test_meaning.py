"""Quotes found by meaning, on made-up statements and with a made-up model: every word stands for one direction."""
import json

import duckdb
import numpy as np
import pandas as pd
import pytest

from fmka import index as index_module, meaning
from fmka.index import Corpus
from fmka.quote import as_text, quote

# What the made-up model knows: these words mean the same.
SAME = {"rubbish": "refuse", "trash": "refuse", "pipes": "pipe", "loo": "toilet", "lavatory": "toilet", "nappy": "diaper", "gap": "clearance", "wide": "width",
        "broad": "width"}
VOCABULARY = "refuse toilet diaper clearance width door roof lift pipe pool ramp fire bin room wall lamp clean table path tray".split()


def vector(text):
    words = [SAME.get(w.strip(".,:;?!()").lower(), w.strip(".,:;?!()").lower()) for w in text.split()]
    v = np.array([float(words.count(w)) for w in VOCABULARY] + [0.2])
    return v / np.linalg.norm(v)


def library(*statements, encode=vector):
    """A corpus with vectors. A statement: (document, clause, text) and what differs from a plain sentence."""
    rows = []
    for n, (doc, clause, text, *more) in enumerate(statements):
        changes = more[0] if more else {}
        lead = changes.pop("lead", [])
        rows.append({"doc_id": doc, "clause": clause, "path": "", "table": "", "heading": "", "page": 1, "kind": "sentence", "lead": json.dumps(lead),
                     "mark": "", "mark_printed": True, "text": text, "printed": True, "line_from": n, "line_to": n + 1, **changes})
    documents = sorted({r["doc_id"] for r in rows})
    chunks = pd.DataFrame([{k: r[k] for k in ("doc_id", "clause", "heading", "page", "line_from", "line_to", "text")} for r in rows])
    corpus = Corpus(chunks, [{"id": d, "title": f"Code {d}", "agency": "X"} for d in documents], rows)
    corpus.search_mode = "hybrid"
    corpus.statement_vectors = np.array([encode(r["text"]) for r in rows], dtype=np.float32)
    corpus.embed_query = encode
    return corpus


FAR = ("b", "9.1", "Lamp posts and roof paths shall be dry.")  # another document, on another subject


def clauses(found):
    return [q["clause"] for q in found]


# ---------- ranking ----------
def test_a_clause_in_other_words_is_found_and_the_page_says_so():
    code = library(("a", "1.1", "Every refuse room shall have a tap."), ("a", "2.1", "Every pool shall have a ladder."), FAR)
    result = quote(code, "Does the rubbish room need water?")
    assert (result["status"], result["search"], clauses(result["quotes"])) == ("found", "meaning", ["1.1"])
    assert result["quotes"][0]["other_words"] and result["quotes"][0]["not_in_quote"] == []
    assert "uses other words than your question" in as_text(result)
    same = quote(code, "Shall every refuse room have a tap?")["quotes"][0]
    assert not same["other_words"] and same["clause"] == "1.1"


def test_meaning_counts_more_than_a_shared_word():
    """"Loo" stands in no document and in no list of the program; "stand" does."""
    code = library(("a", "1.1", "Lamps stand on the ground."), ("a", "2.1", "The toilet is next to the door."), FAR)
    assert clauses(quote(code, "Where must the loo stand?")["quotes"]) == ["2.1"]


def test_words_decide_between_statements_of_the_same_meaning():
    code = library(("a", "1.1", "The door width suits hospital beds."), ("a", "2.1", "The door width suits school classes."), FAR)
    assert clauses(quote(code, "What door width suits school classes?")["quotes"])[0] == "2.1"
    assert clauses(quote(code, "What door width suits hospital beds?")["quotes"])[0] == "1.1"


def test_the_asked_kind_of_quantity_is_preferred_but_not_required():
    code = library(("a", "1.1", "The width of a door shall suit wheelchairs."), ("a", "2.1", "The width of a door shall be at least 850 mm."), FAR)
    result = quote(code, "How wide must a door be?")
    assert clauses(result["quotes"]) == ["2.1"] and result["quotes"][0]["sentences"][0]["highlights"]
    only = library(("a", "1.1", "The width of the door shall suit wheelchairs."), FAR)
    assert clauses(quote(only, "How wide must a door be?")["quotes"]) == ["1.1"]


def test_a_quantity_in_the_question_points_to_a_limit_of_the_same_kind():
    """"Does a 60 sq m room need ...?" is answered by "in any room larger than 75 m2"."""
    code = library(("a", "1.1", "A lamp is needed in every room for 20 years."), ("a", "2.1", "A lamp is needed in every room above 75 square metres."), FAR)
    assert clauses(quote(code, "Do I need a lamp in a 60 sq m room?")["quotes"])[0] == "2.1"


def test_headers_questions_and_unprinted_text_are_never_quoted():
    code = library(("a", "1.1", "What is the width of a pool ramp?"), ("a", "1.2", "Pool | Ramp and its width", {"kind": "header"}),
                   ("a", "1.5", "Ramp of the pool | Its width", {"kind": "label"}),
                   ("a", "1.6", "I own a pool ramp of some width.", {"heading": "Q1 I own a pool ramp of some width. What now?"}),
                   ("a", "1.7", "3.1. Pool and ramp and width", {"heading": "3.1 Pool and ramp and width"}),
                   ("a", "1.3", "Pool ramp width is 2 m.", {"printed": False}), ("a", "1.4", "A ramp to a pool shall be 3 m in width."), FAR)
    result = quote(code, "broad pool ramp")  # as close to all of them
    assert clauses(result["quotes"] + result["closest"])[:2] in (["1.4"], ["1.4", "9.1"])


# ---------- one, several, unsure ----------
def test_near_misses_in_several_documents_make_it_unsure():
    """One document alone gives an answer. A second one with an equally close sentence takes the certainty away."""
    near = [("a", "1.1", "Every refuse room shall have a tap."), ("b", "2.1", "Every refuse room shall have a hook.")]
    result = quote(library(*near), "Does the rubbish room need a lamp?")
    assert result["status"] == "unsure" and result["quotes"] == [] and {q["clause"] for q in result["closest"]} == {"1.1", "2.1"}
    assert "highlights" in result["closest"][0]["sentences"][0] and result["confidence"] < meaning.SURE
    sure = quote(library(near[0], FAR), "Does the rubbish room need a lamp?")
    assert sure["status"] == "found" and sure["confidence"] >= meaning.SURE


def test_the_distance_counts_every_document_also_when_one_fills_the_whole_list(monkeypatch):
    """All of the best statements can come from one document. The next document is then looked up, not taken as absent."""
    monkeypatch.setattr(meaning, "POOL", 2)
    code = library(*[("a", f"{n}.1", f"Door number {n} of the refuse room shall be dry.") for n in range(1, 6)], ("b", "1.1", "The refuse room has a wall."))
    alone = quote(code, "door of the refuse room")["confidence"]
    monkeypatch.setattr(meaning, "POOL", 400)
    assert quote(code, "door of the refuse room")["confidence"] == alone < 1 + meaning.LEAD


def test_places_that_are_as_good_are_shown_together_also_from_one_clause():
    code = library(("a", "1.1", "Inside, a door shall have a width of 850 mm."), ("a", "1.1", "Outside, a door shall have a width of 950 mm."),
                   ("a", "2.1", "The roof shall be flat."), FAR)
    result = quote(code, "How wide must a door be?")
    assert result["status"] == "candidates" and result["message"] == "2 places fit. Compare them."
    assert [q["sentences"][0]["text"][:6] for q in result["quotes"]] == ["Inside", "Outsid"]


def test_at_most_three_places():
    code = library(*[("a", f"{n}.1", f"Door number {n} shall have a width of {n}00 mm.") for n in range(1, 7)], FAR)
    assert len(quote(code, "How wide must a door be?")["quotes"]) == 3


def test_items_of_one_list_that_fit_equally_are_one_quote():
    lead = [["", "A platform must have:"]]
    code = library(("a", "1.1", "a door width of 900 mm;", {"lead": lead, "mark": "(a)"}), ("a", "1.1", "a door width of 800 mm inside;", {"lead": lead, "mark": "(b)"}),
                   ("a", "1.1", "a lamp on the roof of it.", {"lead": lead, "mark": "(c)"}), FAR)
    result = quote(code, "How wide must the door be?")
    assert result["status"] == "found" and [s["mark"] for s in result["quotes"][0]["sentences"]] == ["(a)", "(b)"]


def test_an_interval_for_another_action_is_never_a_best_match():
    code = library(("a", "1.1", "The pool shall be painted once a year."), FAR)
    assert quote(code, "How often must the pool be cleaned?")["status"] == "unsure"
    assert quote(code, "How often must the pool be painted?")["status"] == "found"


def test_nothing_is_found_only_when_no_word_of_the_question_is_known():
    code = library(("a", "1.1", "The pool shall be clean."), FAR)
    assert quote(code, "Zebra xylophone?")["status"] == "not_found"


# ---------- documents ----------
def test_a_named_document_is_the_only_one_that_is_quoted():
    code = library(("a", "1.1", "The pool shall have a door."), ("b", "2.1", "The pool room shall have a wide door."))
    result = quote(code, "Code b: must a pool have a door?")
    assert result["only_in"] == ["Code b"] and clauses(result["quotes"] or result["closest"]) == ["2.1"]
    only = quote(code, "Must a pool have a door?", docs=["a"])
    assert clauses(only["quotes"] or only["closest"]) == ["1.1"]
    assert quote(code, "Must a pool have a door?", docs=["z"])["status"] == "not_found"


def test_a_guide_without_clause_numbers_is_cited_by_its_section_and_page():
    code = library(("a", "", "Pipes shall fall at least 1:100.", {"heading": "3 Drains > 3.3 Pipes", "page": 7}),
                   FAR)
    shown = lambda question: [q for r in [quote(code, question)] for q in r["quotes"] + r["closest"]]
    q = shown("What slope must a pipe have?")[0]
    assert (q["clause"], q["clause_ref"], q["section"], q["reference"]) == (None, None, "3.3", "Code a, section 3.3, PDF page 7")
    code = library(("a", "", "Hotels need two pipes.", {"heading": "Requirement Tables", "page": 64}), FAR)
    assert [(q["section"], q["reference"]) for q in shown("How many pipes does a hotel need?")][:1] == [(None, "Code a, PDF page 64")]
    code = library(("a", "", "A2 The owners pay for the lift.", {"heading": "Q2 Who pays?", "page": 9}), FAR)
    q = next(q for q in shown("Who pays for the lift?") if q["page"] == 9)
    assert q["section"] == "Q2" and q["reference"] == "Code a, Q2, PDF page 9"


# ---------- the text that stands for a statement ----------
def statement(**changes):
    return {"heading": "4 Ramps > 4.2 Gradient", "lead": [["", "Every ramp must be:"]], "kind": "sentence", "text": "dry.", **changes}


def test_a_statement_is_embedded_with_what_stands_above_it():
    assert meaning.statement_text(statement(), "Access Code") == "Access Code. Ramps. Gradient. Every ramp must be:. dry."
    assert meaning.statement_text(statement(heading="", lead=[]), "Access Code") == "Access Code. dry."
    title = statement(lead=[["", "Gradient"], ["a.", "Slope"]])
    assert meaning.statement_text(title, "") == "Ramps. Gradient. Slope. dry.", "the title of the clause does not stand there twice"


def test_a_table_cell_is_written_behind_the_header_of_its_column():
    row = statement(kind="row", text="1:12 | 6000", lead=[["", "Table 5"], ["", "Gradient | Maximum run (mm)"]])
    assert meaning.statement_text(row, "") == "Ramps. Gradient. Table 5. Gradient: 1:12; Maximum run (mm): 6000"
    assert meaning.statement_text({**row, "text": "1:12 | 6000 | dry"}, "").endswith("Table 5 Gradient | Maximum run (mm). 1:12 | 6000 | dry")


def test_packed_vectors_keep_their_order_and_nearly_their_length():
    vectors = np.random.default_rng(1).normal(size=(5, 384))
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    again = meaning.unpack(meaning.pack(vectors))
    assert again.shape == (5, 384) and np.abs(again - vectors).max() < 1e-3 and again.dtype == np.float32


# ---------- in the index ----------
class Model:
    """Encodes a text by its length, so that every row can be recognised."""
    def __init__(self):
        self.texts = []

    def encode(self, texts, **_):
        self.texts += texts
        out = np.zeros((len(texts), index_module.DIM), dtype=np.float32)
        for i, t in enumerate(texts):
            out[i, len(t) % index_module.DIM] = 1.0
        return out


def test_the_built_index_holds_one_vector_for_every_statement_in_the_same_order(tmp_path, monkeypatch):
    class Store:
        def __init__(self, con, dim):
            self.con = con

        def build(self, ids, vectors):
            self.con.execute("create table vectors as select 0 as chunk_id")

    monkeypatch.setattr(index_module, "VectorStore", Store)
    from fmka import demo
    model = Model()
    index_module.build(sources=demo.SOURCES, raw=demo.FOLDER, db=tmp_path / "i.duckdb", model=model)
    built = index_module.Index(tmp_path / "i.duckdb", model=model)
    rows, vectors = built.statement_index.rows, built.statement_vectors
    assert len(rows) == len(vectors) > 100
    assert all(v[len(meaning.statement_text(s, built.titles[s["doc_id"]])) % index_module.DIM] == 1.0 for s, v in zip(rows, vectors))
    built.con.close()
    with duckdb.connect(str(tmp_path / "i.duckdb")) as con:
        con.execute("drop table statement_vectors")
    old = index_module.Index(tmp_path / "i.duckdb", model=model)
    with pytest.raises(RuntimeError, match="older version"):
        old.statement_vectors
    old.con.close()


def test_without_the_search_model_words_decide_as_before():
    code = library(("a", "1.1", "Every refuse room shall have a tap."), FAR)
    code.search_mode = "bm25"
    result = quote(code, "Does the trash place need water?")
    assert result["search"] == "keywords" and result["status"] in ("unsure", "not_found")
    assert quote(code, "Shall every refuse room have a tap?")["status"] == "found"
