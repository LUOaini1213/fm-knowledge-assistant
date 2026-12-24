"""The scorer of the quoted answers: strict about values and clauses, exact intervals, test questions only once."""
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
    (None, 8, "p8", True), (None, 9, "p8", True), (None, 7, "p8", False), (None, 10, "p8", False)])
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
    rows = [{"answerable": True, "right": r, "highlighted": h, "closest_right": c} for r, h, c in
            (([True, False], True, []), ([False, True], False, []), ([False], False, [False]), ([], False, [False, True]))]
    rows += [{"answerable": False, "not_found": True}, {"answerable": False, "not_found": False}]
    counts = ev.count(rows)
    assert {k: (c["k"], c["n"]) for k, c in counts.items()} == {
        "first_right": (1, 4), "first_three_right": (2, 4), "wrong_first": (2, 4), "nothing_shown": (1, 4),
        "right_value_highlighted": (1, 4), "only_among_closest": (1, 4), "correct_not_found": (1, 2)}
    assert (counts["first_right"]["low"], counts["first_right"]["high"]) == (0.006, 0.806)  # Clopper-Pearson, published tables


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


def test_right_clauses_are_counted_from_the_saved_places(tmp_path, monkeypatch):
    shown = [{"document": "code", "clause": c, "page": p} for c, p in (("1.4(a)", 8), ("Table 1.4B", 9), ("1.5", 10), (None, 12))]
    monkeypatch.setattr(ev, "RESULTS", tmp_path)
    monkeypatch.setattr(ev, "load_questions", lambda split: ([
        {"id": "a", "gold": [["code", "1.4"]]}, {"id": "b", "gold": [["code", "1.4"]]}, {"id": "c", "gold": [["code", "p11"]]},
        {"id": "d", "gold": [["code", "1.4"]]}, {"id": "u", "gold": []}], "-"))
    (tmp_path / "quotes_dev.json").write_text(json.dumps({"rows": [
        {"id": "a", "answerable": True, "right": [False], "shown": shown[:1]},
        {"id": "b", "answerable": True, "right": [False, False], "shown": [shown[2], shown[1]]},
        {"id": "c", "answerable": True, "right": [True], "shown": shown[3:]}, {"id": "d", "answerable": True, "right": [], "shown": []},
        {"id": "u", "answerable": False, "shown": shown[:1]}]}))
    counts = ev.right_clauses("dev")
    assert {name: (c["k"], c["n"]) for name, c in counts.items()} == {"first": (2, 4), "first_three": (3, 4)}


@pytest.mark.parametrize("split", ["test", "hidden"])
def test_the_questions_kept_apart_are_scored_once_and_once_more_after_the_fixes(tmp_path, monkeypatch, split):
    monkeypatch.setattr(ev, "RESULTS", tmp_path)
    monkeypatch.setattr(ev, "load_questions", lambda *_: pytest.fail("the questions were loaded again"))
    with pytest.raises(SystemExit, match="have not been scored yet"):
        ev.main(["--split", split, "--after-fixes"])
    (tmp_path / f"quotes_{split}.json").write_text("{}")
    for more in ([], ["--keywords"], ["--out", str(tmp_path / "again.json")]):
        with pytest.raises(SystemExit, match="scored once"):
            ev.main(["--split", split, *more])
    assert ev.scored_once(split, None, True) == tmp_path / f"quotes_{split}_after_fixes.json"
    with pytest.raises(SystemExit, match="into their own file"):
        ev.main(["--split", split, "--after-fixes", "--out", str(tmp_path / "again.json")])
    (tmp_path / f"quotes_{split}_after_fixes.json").write_text("{}")
    with pytest.raises(SystemExit, match="scored once"):
        ev.main(["--split", split, "--after-fixes"])


@pytest.mark.parametrize("file", [ev.QUESTIONS, ev.HIDDEN])
def test_the_questions_kept_apart_cannot_be_scored_as_another_file(tmp_path, file):
    with pytest.raises(SystemExit, match="holds test or hidden questions"):
        ev.main(["--questions", str(file), "--out", str(tmp_path / "x.json")])


def test_splits_do_not_overlap_and_tuning_never_loads_test_questions():
    dev, tuning, test, hidden = ({q["id"] for q in ev.load_questions(s)[0]} for s in ("dev", "tuning", "test", "hidden"))
    assert dev == ev.DEV and len(dev) == 24 and len(test) == 24 and not dev & test and not tuning & (dev | test)
    assert len(hidden) == 36 and not hidden & (dev | test | tuning)


def test_the_hidden_questions_in_the_common_format():
    """Place: the clause number, or the PDF page in a document that is read without clause numbers."""
    rows = {q["id"]: q for q in ev.load_questions("hidden")[0]}
    assert rows["h01"]["gold"] == [["firecode2023", "9.9.4"]] and rows["h18"]["gold"] == [["gm_maintainability_eb", "p102"]]
    assert sum(bool(q.get("unanswerable")) for q in rows.values()) == 8 and all(q["expect"] or q.get("unanswerable") for q in rows.values())
    assert ev.common_format(rows["h01"]) is rows["h01"]
    # The first result was scored from a converted copy of the file; its fingerprint shows that the questions are the same.
    copy = "".join(json.dumps(q, ensure_ascii=False) + "\n" for q in rows.values())
    first = json.loads((ROOT / "eval" / "results" / "quotes_hidden.json").read_text(encoding="utf-8"))
    assert first["questions_sha256"] == hashlib.sha256(copy.encode()).hexdigest()
