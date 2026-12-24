"""The scorer of the quoted answers: strict about values and clauses, exact intervals, final questions only once."""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from fmka import demo

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("eval_quotes", ROOT / "eval" / "eval_quotes.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def quotation(text, clause="2.2.7", page=35, kind="sentence", lead=(), highlights=()):
    return {"document": "code", "clause": clause, "clause_ref": clause, "page": page, "lead": [list(x) for x in lead],
            "sentences": [{"text": text, "kind": kind, "page": page, "mark": "", "highlights": list(highlights)}]}


# ---------- values ----------
@pytest.mark.parametrize("expected, text, shown", [
    ("850", "shall be not less than 850mm.", True), ("850 mm", "of 850 mm", True), ("850 mm", "of 850 m", False),
    ("15%", "not less than 15% of the floor", True), ("15%", "at least 15 mm", False), ("5", "at least 50 mm", False),
    ("1 hour", "at least 1-hr fire resistance", True), ("1/2 hour", "a ½-hr door", True), ("2 hours", "at least two hours", True),
    ("4", "see Table 4 and Cl.4.2", False), ("4", "a clear width of at least 4m.", True),
    ("25 persons", "not exceeding 25 persons", True), ("1.2 m2", "of 1.2 sq m shall", True), ("300 °C", "exceeding 300ºC.", True),
    ("460 mm", "between 460 and 480 mm", True), ("10 years", "at 10-yearly intervals", True), ("1.45", "baseline is 1.45", True),
    ("SS 578", "in accordance with SS 578.", True), ("SS 57", "in accordance with SS 578.", False),
    ("1:12", "a gradient of 1:12 or less", True), ("1:1", "a gradient of 1:12 or less", False),
    ("1800 3425222", "by calling 1800 3425222 for", True), ("1800 3425222", "by calling 1800 or 3425222", False),
    ("1200 x 1200", "Min 1200 x 1200 clear", True), ("200", "200 per 100 sq m gross floor area", True),
    ("KPI", "based on the KPI set", True), ("KPI", "based on KPIs", False), ("5,000 m2", "over 5000 m2", True),
])
def test_a_value_counts_only_as_a_whole_quantity_with_its_unit(expected, text, shown):
    assert ev.value_is_shown(expected, quotation(text)) is shown


def test_the_unit_of_a_table_column_may_stand_in_the_header():
    row = quotation("1:12 | 6000", kind="row", lead=[["", "Maximum run of ramp (mm)"]])
    assert ev.value_is_shown("6000 mm", row) and not ev.value_is_shown("6000 kg", row)


def test_highlight_check_looks_only_at_the_marked_part():
    text = "a width of 850 mm and a height of 2 m"
    assert ev.value_is_shown("850 mm", quotation(text, highlights=[(11, 17)]), marked_only=True)
    assert not ev.value_is_shown("2 m", quotation(text, highlights=[(11, 17)]), marked_only=True)


# ---------- clauses ----------
@pytest.mark.parametrize("shown, page, gold, right", [
    ("2.2.7", 35, "2.2.7", True), ("2.2.7", 35, "2.2", True), ("2.2", 35, "2.2.7", False), ("2.2.70", 35, "2.2.7", False),
    (None, 8, "p8", True), (None, 9, "p8", True), (None, 7, "p8", False), (None, 10, "p8", False),
    ("Appendix 02, 4.1", 283, "Appendix 02", True), ("Appendix 02, 4.1", 283, "Appendix 02, 4.1", True), ("Appendix 02", 283, "Appendix 02, 4.1", False)])
def test_a_clause_may_be_more_exact_but_not_less(shown, page, gold, right):
    assert ev.clause_is_right(quotation("x", clause=shown, page=page), [["code", gold]]) is right
    assert not ev.clause_is_right(quotation("x", clause=shown, page=page), [["other", gold]])


def test_right_needs_both_the_clause_and_every_value():
    question = {"gold": [["code", "2.2.7"]], "expect": ["850", "2"]}
    assert ev.is_right(quotation("850 mm wide and 2 m high"), question)
    assert not ev.is_right(quotation("850 mm wide"), question)
    assert not ev.is_right(quotation("850 mm wide and 2 m high", clause="2.2.8"), question)


# ---------- counting ----------
def test_counts_and_exact_intervals():
    row = lambda status, right, marked, closest, clause: {"answerable": True, "status": status, "right": right, "highlighted": marked,
                                                          "closest_right": closest, "first_clause_right": clause}
    rows = [row("found", [True], True, [], True), row("candidates", [False, True], False, [], True), row("found", [False], False, [], False),
            row("unsure", [], False, [False, True], True), row("unsure", [], False, [True], True), row("unsure", [], False, [False], False)]
    rows += [{"answerable": False, "status": "unsure", "not_found": True}, {"answerable": False, "status": "found", "not_found": False}]
    counts = ev.count(rows)
    assert {k: (c["k"], c["n"]) for k, c in counts.items()} == {
        "first_right": (1, 6), "first_three_right": (2, 6), "first_clause_right": (2, 6), "wrong_first": (2, 6), "right_value_highlighted": (1, 6),
        "nothing_shown": (3, 6), "only_among_closest": (2, 6), "top_sentence_right": (2, 6), "top_clause_right": (4, 6), "right_on_page": (4, 6),
        "best_match_right": (1, 3), "correct_not_found": (1, 2)}
    assert (counts["correct_not_found"]["low"], counts["correct_not_found"]["high"]) == (0.013, 0.987)  # Clopper-Pearson, published tables


@pytest.mark.parametrize("k, n, low, high", [(0, 10, 0.0, 0.3085), (10, 10, 0.6915, 1.0), (5, 10, 0.1871, 0.8129)])
def test_interval_against_published_values(k, n, low, high):
    assert ev.interval(k, n) == (pytest.approx(low, abs=1e-4), pytest.approx(high, abs=1e-4))


# ---------- the whole path on the fictional code ----------
def test_scoring_on_the_fictional_code_and_no_document_text_in_the_result():
    questions = [
        {"id": "a", "q": "How wide must the entrance door of a site office be?", "gold": [["fictional_site_code", "2.2.1"]], "expect": ["950 mm"]},
        {"id": "b", "q": "How wide must the entrance door of a site office be?", "gold": [["fictional_site_code", "2.2.1"]], "expect": ["900 mm"]},
        {"id": "c", "q": "How many parking spaces does a site office need?", "gold": [], "expect": [], "unanswerable": True},
        {"id": "d", "q": "How high must a hoarding on a private road be?", "gold": [["fictional_site_code", "4.1.1"]], "expect": ["2.2 m"]}]
    report = ev.evaluate(demo.corpus(), questions, raw=demo.FOLDER)
    assert [r.get("right") for r in report["rows"]] == [[True], [False], None, []] and report["rows"][2]["not_found"] is True
    assert [r.get("first_clause_right") for r in report["rows"]] == [True, True, None, True]
    assert True in report["rows"][3]["closest_right"] and report["counts"]["only_among_closest"]["k"] == 1
    assert report["word_for_word"]["k"] == report["word_for_word"]["n"] == 2 + sum(len(r["closest"]) for r in report["rows"])
    saved = json.dumps(report)
    assert "entrance door" not in saved and "not less than" not in saved


def test_word_for_word_check_finds_a_changed_quote():
    from fmka.quote import quote
    q = quote(demo.corpus(), "How wide must the entrance door of a site office be?")["quotes"][0]
    source = demo.corpus().sources["fictional_site_code"]
    assert ev.is_printed(q, source, demo.FOLDER)
    q["sentences"][0]["text"] = q["sentences"][0]["text"].replace("950", "850")
    assert not ev.is_printed(q, source, demo.FOLDER)


def test_word_for_word_check_covers_the_marker_and_the_lead_in():
    from fmka.quote import quote
    source = demo.corpus().sources["fictional_site_code"]
    q = quote(demo.corpus(), "How deep must the tread of a step be?")["quotes"][0]
    assert q["sentences"][0]["mark"] == "b." and q["lead"] and ev.is_printed(q, source, demo.FOLDER)
    for change in (lambda x: x["sentences"][0].update(mark="c."), lambda x: x["lead"].append(["", "Steps to a hoarding shall be:"])):
        wrong = json.loads(json.dumps(q))
        change(wrong)
        assert not ev.is_printed(wrong, source, demo.FOLDER)
    q["sentences"][0]["mark"] = "c. …"  # says itself that words are left out
    assert ev.is_printed(q, source, demo.FOLDER)


# ---------- the questions that are kept apart until the end ----------
def final_file(tmp_path, question="A new question about doors?"):
    path = tmp_path / "final.jsonl"
    path.write_text(json.dumps({"id": "f1", "question": question, "answerable": True, "document": "firecode2023", "clause": "2.3.9", "pdf_page": 41,
                                "values": ["850 mm"], "also_right": []}) + "\n", encoding="utf-8")
    return path


def test_the_final_questions_are_scored_once_with_committed_code(tmp_path, monkeypatch):
    path = final_file(tmp_path)
    monkeypatch.setattr(ev, "FINAL", tmp_path / "quotes_final.json")
    monkeypatch.setattr(ev, "commit", lambda: "1234567-dirty")
    with pytest.raises(SystemExit, match="Commit src/"):
        ev.score_final(path)
    monkeypatch.setattr(ev, "commit", lambda: "1234567")
    assert ev.score_final(path) == tmp_path / "quotes_final.json"
    (tmp_path / "quotes_final.json").write_text("{}")
    with pytest.raises(SystemExit, match="already scored"):
        ev.main(["--final", str(path)])


@pytest.mark.parametrize("split", ev.SPLITS)
def test_development_questions_are_never_the_final_ones(tmp_path, monkeypatch, split):
    monkeypatch.setattr(ev, "FINAL", tmp_path / "quotes_final.json")
    monkeypatch.setattr(ev, "commit", lambda: "1234567")
    with pytest.raises(SystemExit, match="holds development questions"):
        ev.score_final(final_file(tmp_path, ev.load_questions(split)[0][0]["q"]))


@pytest.mark.parametrize("arguments", [[], ["--all", "--split", "dev"], ["--questions", "x"], ["--final", "x", "--keywords"], ["--split", "dev", "--out", "x"]])
def test_unclear_commands_are_refused(arguments):
    with pytest.raises(SystemExit) as stop:
        ev.main(arguments)
    assert stop.value.code == 2


def test_the_sets_do_not_overlap():
    sets = {s: ev.load_questions(s)[0] for s in ev.SPLITS}
    assert {s: (len(q), sum(bool(r.get("unanswerable")) for r in q)) for s, q in sets.items()} == {
        "dev": (24, 4), "tuning": (93, 26), "test": (24, 4), "hidden": (36, 8), "dev2": (60, 15)}
    for part in ("id", "q"):
        assert len({r[part] for q in sets.values() for r in q}) == 237


def test_the_hidden_questions_in_the_common_format():
    """Place: the clause number, or the PDF page in a document that is read without clause numbers."""
    rows = {q["id"]: q for q in ev.load_questions("hidden")[0]}
    assert rows["h01"]["gold"] == [["firecode2023", "9.9.4"]] and rows["h18"]["gold"] == [["gm_maintainability_eb", "p102"]]
    assert sum(bool(q.get("unanswerable")) for q in rows.values()) == 8 and all(q["expect"] or q.get("unanswerable") for q in rows.values())
    assert ev.common_format(rows["h01"]) is rows["h01"]
    # The first result was scored from a converted copy of the file; its fingerprint shows that the questions are the same.
    copy = "".join(json.dumps(q, ensure_ascii=False) + "\n" for q in rows.values())
    first = json.loads((ROOT / "eval" / "results" / "first_round" / "quotes_hidden.json").read_text(encoding="utf-8"))
    assert first["questions_sha256"] == hashlib.sha256(copy.encode()).hexdigest()


@pytest.mark.parametrize("place, gold", [
    (["firecode2023", "9.5.2b.(4)(c), p191"], "9.5.2"), (["psi_engineer2024", "Annex A item 15, p20"], "Annex A"), (["firecode2023", "p148"], "p148"),
    (["copeh2024", "Appendix 2 (c), p35"], "Appendix 2"), (["gm_maintainability_eb", "3.3.2, p135"], "p135"), (["firecode2023", "Table 3, p60"], "p60")])
def test_a_further_place_is_read_as_a_clause_or_as_a_page(place, gold):
    """A guide that is cited by page has the page as its place, also when the file names a section."""
    question = {"id": "x", "question": "?", "answerable": True, "document": "firecode2023", "clause": "Appendix 02, 4.1", "pdf_page": 283,
                "values": ["1"], "also_right": [place]}
    assert ev.common_format(question)["gold"] == [["firecode2023", "Appendix 02, 4.1"], [place[0], gold]]
