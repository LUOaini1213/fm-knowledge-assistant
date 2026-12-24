"""Quoted answers on the fictional code: right clause, exact words, marked quantity, honest "not found"."""
import io
import json
import sys

import pandas as pd
import pytest

from fmka import demo, quote as rules
from fmka.index import Corpus
from fmka.quote import as_text, quote, read_abbreviations, stem, whole_clause, words


@pytest.fixture(scope="module")
def code():
    return demo.corpus()


def marked(q):
    return [s["text"][a:b] for s in q["sentences"] for a, b in s["highlights"]]


@pytest.mark.parametrize("question, clause, value", [
    ("How wide must the entrance door of a site office be?", "2.2.1", ["not less than 950 mm"]),
    ("How often must portable electrical equipment be checked?", "2.3.3", ["every 4 months"]),
    ("What fire resistance is needed between stacked cabins?", "3.1.2b.", ["at least 45 minutes"]),
    ("How wide must the outside stairs of stacked cabins be?", "3.1.2c.(2)", ["at least 900 mm"]),
    ("How deep must the tread of a step be?", "2.2.2b.", ["at least 260 mm"]),
    ("How many people may use one drinking water point?", "2.3.4", ["At least one", "every 40 persons"]),
    ("What wind speed must a hoarding be designed for?", "4.1.2", ["22 m/s"]),
])
def test_the_right_clause_is_quoted_word_for_word(code, question, clause, value):
    result = quote(code, question)
    first = result["quotes"][0]
    assert (first["clause_ref"], marked(first)) == (clause, value)
    printed = " ".join((demo.FOLDER / "code.txt").read_text(encoding="utf-8").split())
    assert all(s["text"] in printed for s in first["sentences"])
    assert result["note"] and "exceptions" in result["note"]


def test_a_quote_says_where_it_stands(code):
    q = quote(code, "How wide must the entrance door of a site office be?")["quotes"][0]
    assert (q["edition"], q["page"], q["heading"]) == (
        "First edition, 2026", 3, "2 SITE OFFICES > 2.2 ACCESS > 2.2.1 Entrance door")
    assert q["reference"].endswith("clause 2.2.1, PDF page 3") and q["not_in_quote"] == []


@pytest.mark.parametrize("question", [
    "How many parking spaces does a site office need?",      # no such subject
    "How deep must the steps to a cabin be painted?",
    "How often must a hoarding be painted?",                 # hoardings are checked every 2 weeks, not painted
    "What does a site office cost?",                         # no amounts of money in the code
    "How warm must a site office be?",
])
def test_without_a_clear_match_the_closest_sentences_are_shown_as_unsure(code, question):
    """Never "not found": the tool cannot tell a question that it misses from one that the documents do not answer."""
    result = quote(code, question)
    assert result["status"] == "unsure" and result["quotes"] == [] and result["closest"]
    assert result["message"] == rules.UNSURE and "may still cover this" in rules.UNSURE
    assert all(q["reference"] and q["page"] and q["sentences"][0]["text"] and not marked(q) for q in result["closest"])


def test_not_found_only_when_no_word_of_the_question_is_in_the_documents(code):
    result = quote(code, "Zebra xylophone?")
    assert (result["status"], result["message"], result["quotes"], result["closest"]) == ("not_found", rules.NOT_FOUND, [], [])


def test_the_sentence_that_answers_is_shown_even_when_it_is_not_sure():
    code = small(("1.1", "Permanent meters shall record at intervals of 5 minutes."), ("2.1", "Paths shall be swept."))
    result = quote(code, "What logging pace do the permanent sensors in new cooling plants need?")
    assert result["status"] == "unsure" and result["closest"][0]["sentences"][0]["text"].startswith("Permanent meters")


def test_closest_clauses_are_filled_up_without_the_kind_and_the_action():
    """A clause in other words ("a competent person looks at ...") must not vanish from the list."""
    code = small(("1.1", "The refuse chute shall be kept clean."), ("2.1", "Paths shall be dry."))
    result = quote(code, "How often must a refuse chute be repainted?")
    assert result["status"] == "unsure" and [q["clause"] for q in result["closest"]] == ["1.1"]


def test_a_number_in_the_question_finds_its_table_row(code):
    q = quote(code, "How many exits does a site office for 45 people need?")["quotes"][0]
    assert q["clause_ref"] == "Table 2.2A" and q["sentences"][0]["text"] == "21 - 60 | 2 | 25 m"
    assert marked(q) == ["2"]
    assert q["reference"].endswith("Table 2.2A (clause 2.2), PDF page 3")


def test_the_old_text_of_an_amended_clause_is_not_quoted(code):
    result = quote(code, "How high must a hoarding along a public road be?")
    assert marked(result["quotes"][0]) == ["at least 2.2 m"]
    assert "1.8 m" not in json.dumps(result)


def small(*statements, titles=None, search=True, **changes):
    """A corpus of made-up statements: (clause, text, lead). Every clause is one chunk, so the search can find it."""
    rows = [{"doc_id": "code", "clause": c, "path": "", "table": "", "heading": "", "page": 1, "kind": "sentence",
             "lead": json.dumps(lead), "mark": mark, "mark_printed": True, "text": text, "printed": True, "line_from": n,
             "line_to": n + 1, **changes}
            for n, (c, text, lead, mark) in enumerate((*s, *([], "")[len(s) - 2:]) for s in statements)]
    chunks = pd.DataFrame([{"doc_id": "code", "clause": r["clause"], "heading": "", "page": 1, "line_from": r["line_from"],
                            "line_to": r["line_to"], "text": r["text"] if search else "nothing here"} for r in rows])
    return Corpus(chunks, [{"id": "code", "title": (titles or "A code")}], rows)


def test_similar_clauses_are_shown_side_by_side_and_clear_cases_alone():
    near = small(("1.1", "A fire door shall be at least 900 mm wide."), ("2.1", "A fire door in a hospital shall be at least 1200 mm wide."),
                 ("3.1", "Gravel paths shall be raked every 2 weeks."))
    result = quote(near, "How wide must a fire door be?")
    assert result["status"] == "candidates" and [q["clause"] for q in result["quotes"]] == ["1.1", "2.1"]
    clear = small(("1.1", "A fire door shall be at least 900 mm wide."), ("2.1", "A window shall be at least 600 mm wide."))
    result = quote(clear, "How wide must a fire door be?")
    assert result["status"] == "found" and [q["clause"] for q in result["quotes"]] == ["1.1"]


def test_at_most_three_quotes():
    many = small(*[(f"{n}.1", f"A door of type {n} shall be at least {n}00 mm wide.") for n in range(1, 7)])
    assert len(quote(many, "How wide must a door be?")["quotes"]) == 3


def test_a_statement_without_the_asked_kind_of_quantity_is_no_answer():
    code = small(("1.1", "The exit door width shall suit the number of people."), ("2.1", "The exit door width shall be at least 850 mm."))
    assert [q["clause"] for q in quote(code, "What is the width of an exit door?")["quotes"]] == ["2.1"]
    only_words = small(("1.1", "The exit door width shall suit the number of people."))
    assert quote(only_words, "What is the width of an exit door?")["status"] == "unsure"


def test_a_match_outside_the_searched_clauses_needs_nearly_all_words():
    """Words alone are weak evidence. 0.60 is enough only when the search found the same clause."""
    statement = ("1.1", "A cooling tower shall stand 5 m from a window.")
    question = "How far must a cooling tower be from a balcony window?"  # "balcony" is missing
    assert quote(small(statement), question)["status"] == "found"
    assert quote(small(statement, search=False), question)["status"] == "unsure"
    assert quote(small(statement, search=False), "How far must a cooling tower be from a window?")["status"] == "found"


def test_a_second_item_is_added_for_the_other_half_of_the_question():
    lead = [["", "A platform lift must have:"]]
    code = small(("1.1", "a door opening of 900 mm; and", lead, "(a)"), ("1.1", "a floor space of 1500 mm by 1500 mm.", lead, "(b)"),
                 ("1.1", "a call button of 30 mm.", lead, "(c)"))
    q = quote(code, "What door opening and floor space must a platform lift have?")["quotes"][0]
    assert [s["mark"] for s in q["sentences"]] == ["(a)", "(b)"] and q["not_in_quote"] == []
    assert [s["mark"] for s in quote(code, "What door opening must a platform lift have?")["quotes"][0]["sentences"]] == ["(a)"]


def test_an_item_of_another_list_is_never_added():
    """Two lists of the same clause: their items must not be read as one sentence."""
    code = small(("1.1", "a door opening of 900 mm; and", [["", "A platform lift must have:"]], "(a)"),
                 ("1.1", "a floor space of 1500 mm by 1500 mm.", [["", "A changing room must have:"]], "(b)"))
    q = quote(code, "What door opening and floor space must a platform lift have?")["quotes"][0]
    assert [s["mark"] for s in q["sentences"]] == ["(a)"] and "floor" in q["not_in_quote"]


def test_an_interval_for_another_action_is_no_answer():
    """The archived failure of the generated answers: an interval that belongs to something else."""
    code = small(("1.1", "The refuse chute shall be sized for a daily output of 500 kg."))
    assert quote(code, "How often must a refuse chute be cleaned?")["status"] == "unsure"
    code = small(("1.1", "The refuse chute shall be cleaned every 6 months."))
    assert quote(code, "How often must a refuse chute be cleaned?")["status"] == "found"
    # "Cleaned" is so common here that a statement without it still covers most of the question.
    common = [(f"{n}.1", f"The {room} shall be cleaned well.") for n, room in enumerate("hall yard shed roof lane path".split(), start=2)]
    code = small(("1.1", "The refuse chute shall be inspected every 6 months."), *common)
    assert quote(code, "How often must a refuse chute be inspected?")["quotes"][0]["clause"] == "1.1"
    assert quote(code, "How often must a refuse chute be cleaned?")["status"] == "unsure"


@pytest.mark.parametrize("text", ["The chute shall be cleaned at least once a year.", "The chute shall be cleaned every month."])
def test_a_frequency_without_a_number_answers_how_often(text):
    assert quote(small(("1.1", text)), "How often must the chute be cleaned?")["status"] == "found"


def test_check_inspect_and_examine_are_the_same_action_and_carried_out_is_none():
    code = small(("1.1", "A competent person shall check the scaffold every 7 days."))
    for question in ("How often must a scaffold be inspected?", "How often must a scaffold be examined?"):
        assert quote(code, question)["status"] == "found"
    code = small(("1.1", "An inspection of the scaffold is needed every 7 days."))
    assert quote(code, "How often must an inspection of the scaffold be carried out?")["status"] == "found"


def test_how_bright_is_a_kind_of_quantity_and_not_a_missing_word(code):
    q = quote(code, "How bright must corridors be?")["quotes"][0]
    assert (q["clause_ref"], marked(q), q["not_in_quote"]) == ("2.3.1", ["at least 80 lux"], [])


def test_a_missing_word_for_the_measure_is_no_sign_of_a_bad_match():
    code = small(("1.1", "The gate shall be at least 900 mm."), ("2.1", "The roof shall be cleaned often."), ("3.1", "Paths shall be dry."))
    assert quote(code, "How wide must the gate be?")["quotes"][0]["clause"] == "1.1"


def test_rare_words_count_more_than_common_ones():
    """Every clause is about doors; "hospital" decides, although "door" and "store" both match in the other clause."""
    others = [(f"{n}.1", f"The door of store {n} shall be at least 700 mm wide.") for n in range(1, 9)]
    code = small(*others, ("9.1", "In a hospital it shall be at least 1200 mm wide."))
    assert quote(code, "How wide must the door of a hospital store be?")["quotes"][0]["clause"] == "9.1"


def test_a_quantity_is_preferred_when_the_question_does_not_show_its_kind():
    code = small(("1.1", "The turning area of a lorry shall be kept free."), ("2.1", "The turning area of a lorry shall be 9 m across."))
    assert quote(code, "What turning area does a lorry need?")["quotes"][0]["clause"] == "2.1"
    assert quote(code, "Which turning does a lorry take?")["quotes"][0]["clause"] == "2.1"


def test_the_clause_that_the_search_ranks_first_wins_a_tie():
    text = "The stair shall be at least 900 mm wide."
    code = small(("1.1", text), ("2.1", text))
    code.bm25.top = lambda query, k, allowed_ids=None: [(1, 2.0), (0, 1.0)]
    assert [q["clause"] for q in quote(code, "How wide must the stair be?")["quotes"]] == ["2.1", "1.1"]
    code.bm25.top = lambda query, k, allowed_ids=None: [(0, 2.0), (1, 1.0)]
    assert [q["clause"] for q in quote(code, "How wide must the stair be?")["quotes"]] == ["1.1", "2.1"]


def test_words_missing_from_the_quote_are_named():
    code = small(("1.1", "A cooling tower shall stand 5 m from a window."), ("2.1", "A balcony shall be dry."))
    q = quote(code, "How far must a cooling tower be from a balcony window?")["quotes"][0]
    assert q["not_in_quote"] == ["balcony"] and q["only_around"] == []  # although another clause has the word


def test_words_that_stand_only_around_the_sentence_are_named_apart(code):
    """"Guard rail height": the item about toe boards matches only through the title and the lead-in of the list."""
    q = quote(code, "guard rail height")["quotes"][0]
    assert q["clause_ref"] == "5.1.2c." and set(q["only_around"]) == {"guard", "rail"} and "height" not in q["not_in_quote"]
    q = quote(code, "How wide must the outside stairs of stacked cabins be?")["quotes"][0]
    assert q["not_in_quote"] == [] and set(q["only_around"]) == {"outside", "stairs", "stacked", "cabins"}


def test_the_other_part_of_a_double_question_is_named(code):
    q = quote(code, "How often must a hoarding be checked and how high must it be?")["quotes"][0]
    assert q["clause_ref"] == "4.1.4" and q["also_asked"] == [["length"]] and q["not_in_quote"] == ["high"]
    assert "also asks" in as_text(quote(code, "How often must a hoarding be checked and how high must it be?"))
    assert quote(code, "How often must a hoarding be checked?")["quotes"][0]["also_asked"] == []


@pytest.mark.parametrize("text, heading", [
    ("Clear width of an exit door", "1 GENERAL > 1.1 Clear width of an exit door"),   # the title of its clause
    ("Clear width of an exit door for wheelchairs", "1.1 Clear width of an exit"),    # a title that goes on in the next line
    ("Clear width of an exit door for wheelchairs", "")])                             # a title above other statements
def test_a_title_is_never_an_answer(text, heading):
    lead = [] if heading else [["", text]]
    code = small(("1.1", text), ("1.1", "It shall suit the number of people.", lead), heading=heading)
    result = quote(code, "Which clear width of an exit door for wheelchairs applies?")
    assert text not in [s["text"] for q in result["quotes"] + result["closest"] for s in q["sentences"]]


def test_a_title_with_a_quantity_can_answer():
    text = "Provide at least a 600 mm walkway to planter boxes"
    code = small(("1.1", text), ("1.1", "Show it on the drawings.", [["", text]]))
    assert quote(code, "How wide must the walkway to planter boxes be?")["quotes"][0]["sentences"][0]["text"] == text


@pytest.mark.parametrize("text", ["Figure 3 The width of an exit door", "The width of an exit door shall be as follows:"])
def test_captions_and_words_that_only_introduce_a_list_are_no_answer(text):
    assert quote(small(("1.1", text)), "Which width of an exit door applies?")["status"] == "not_found"


def test_the_definition_comes_first_when_the_question_asks_what_a_term_means(code):
    for question in ('What does "hoarding" mean?', "What is a hoarding?", "What is meant by a competent person?"):
        first = quote(code, question)["quotes"][0]
        assert first["clause"] == "1.3" and "means" in first["sentences"][0]["text"], question


def test_a_question_in_another_script_is_turned_away_not_half_read(code):
    for question in ("site office 的门要多宽?", "入口门的净宽最少要多少？", "Как широка дверь site office?"):
        result = quote(code, question)
        assert (result["status"], result["quotes"], result["closest"]) == ("not_english", [], [])
    assert quote(code, "Is the entrance door of a site office ≥ 950 mm², 5 µm or ½ m wide?")["status"] != "not_english"


def test_a_document_named_in_front_is_the_only_one_searched_and_its_name_is_no_missing_word():
    door = ("1.1", "A fire door shall be at least 900 mm wide.")
    code = small(door, titles="Code of Practice for Hospitals 2023")
    result = quote(code, "Hospitals code: how wide must a fire door be?")
    assert result["status"] == "found" and result["only_in"] == ["Code of Practice for Hospitals 2023"]
    assert result["quotes"][0]["cover"] == 1.0 and "Searched only in" in as_text(result)
    for other in ("Petrol station on our estate", "Hospitals next to petrol stations"):  # not the name of a document
        result = quote(code, f"{other}: how wide must a fire door be?")
        assert result["only_in"] == [] and any(w.startswith("petrol") for q in result["quotes"] + result["closest"] for w in q["not_in_quote"])


def test_a_list_marker_is_shown_only_where_it_is_printed():
    items = ("1.1", "A fire door shall be at least 900 mm wide.", [["", "Doors:"]], "(b)")
    question = "How wide must a fire door be?"
    assert quote(small(items), question)["quotes"][0]["sentences"][0]["mark"] == "(b)"
    second = small(items, mark_printed=False)  # not the first sentence of the item
    assert quote(second, question)["quotes"][0]["sentences"][0]["mark"] == "(b) …"
    assert whole_clause(second, "code", clause="1.1")[0]["mark"] == ""


def test_text_that_is_not_printed_in_this_order_is_never_quoted():
    code = small(("1.1", "A fire door shall be at least 900 mm wide."))
    for row in code.statements():
        row["printed"] = False
    result = quote(code, "How wide must a fire door be?")
    assert (result["quotes"], result["closest"]) == ([], [])


@pytest.mark.parametrize("clause, path, shown", [
    ("9.7.2", "a.(3)", "9.7.2a.(3)"), ("1.6", "(j)ii.", "1.6(j)ii."), ("3.15.20", "1.", "3.15.20, item 1"),
    ("Appendix 5", "1.", "Appendix 5, item 1"), ("Annex 3A", "a.", "Annex 3A, item a"), ("4.2", "", "4.2"), ("", "a.", "")])
def test_the_place_in_a_clause_never_reads_like_another_clause(clause, path, shown):
    assert rules.place_in_clause(clause, path) == shown


def test_document_filter():
    code = small(("1.1", "A fire door shall be at least 900 mm wide."))
    assert quote(code, "How wide must a fire door be?", docs=["code"])["quotes"]
    assert quote(code, "How wide must a fire door be?", docs=["other"])["status"] == "not_found"


def test_abbreviations_are_read_from_the_documents():
    found = read_abbreviations(["A Certificate of Conformity (CoC) is needed. Persons with disabilities (PWDs) may ask."])
    assert found == {"coc": {"certificat", "conformity"}, "pwd": {"person", "disabiliti"}} or set(found) == {"coc", "pwd"}
    code = small(("1.1", "A Certificate of Conformity (CoC) is needed for doors."), ("2.1", "The CoC is valid for 5 years."))
    assert quote(code, "How many years is a certificate of conformity valid?")["quotes"][0]["clause"] == "2.1"


def test_word_forms_and_everyday_words_meet():
    assert stem("inspected") == stem("inspections") == "inspect" and stem("glass") == "glass"
    assert words("How wide is the apartment?") == [("width", "wide"), (stem("residential"), "apartment")]


def test_whole_clause_for_reading_the_conditions(code):
    lines = whole_clause(code, "fictional_site_code", clause="2.2.1")
    assert any(line["text"].startswith("Exception:") for line in lines)
    assert [line["depth"] for line in whole_clause(code, "fictional_site_code", clause="3.1.2")][-1] == 2
    assert len(whole_clause(code, "fictional_site_code", table="Table 2.2A")) == 4  # header and three rows
    assert whole_clause(code, "fictional_site_code", clause="9.9") == []


def test_plain_text_for_the_command_line(code):
    text = as_text(quote(code, "How wide must the outside stairs of stacked cabins be?"))
    assert "clause 3.1.2c.(2), PDF page 5" in text and "> (2) have a clear width of at least 900 mm." in text
    assert text.endswith(rules.NOTE)
    unsure = as_text(quote(code, "How many parking spaces does a site office need?"))
    assert unsure.startswith(rules.UNSURE) and "   ? " in unsure and "   > " not in unsure
    assert as_text(quote(code, "Zebra xylophone?")) == rules.NOT_FOUND


def test_command_line_on_the_fictional_code(capsys, monkeypatch):
    from fmka import cli
    cli.main(["quote", "--demo", "How wide must the entrance door be?"])
    assert "clause 2.2.1, PDF page 3" in capsys.readouterr().out
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="ascii"))
    monkeypatch.setattr("fmka.quote.as_text", lambda result: "at least 2 m\u00b2")
    cli.main(["quote", "--demo", "How large must a room be?"])  # no crash on a console without "\u00b2"


def test_without_an_index_the_command_line_says_what_to_do(tmp_path, monkeypatch):
    from fmka import cli, index
    monkeypatch.setattr(index.Index.__init__, "__defaults__", (tmp_path / "none.duckdb", None))
    for command in ("quote", "search", "ask"):
        with pytest.raises(SystemExit, match="fmka.cli fetch, then python -m fmka.cli build"):
            cli.main([command, "How wide must a door be?"])


def test_every_rule_is_a_named_number():
    """The evaluation report records these; a rule that is not listed there would go unnoticed."""
    names = {"WEIGHTS", "SEARCH_BONUS", "QUANTITY_BONUS", "CLAUSES_SEARCHED", "MIN_COVER", "SURE_COVER",
             "CLOSE", "MAX_QUOTES", "SECOND_PART"}
    assert all(hasattr(rules, name) for name in names)
