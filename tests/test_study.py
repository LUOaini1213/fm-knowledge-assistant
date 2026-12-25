"""Timing study: checked questions, a fixed and balanced order, the server's clock, and a file that survives everything."""
import json

import pytest
from fastapi.testclient import TestClient

from fmka import api, study
from fmka.study import CAP_SECONDS, QuestionFileError, Session, clause_is_right, plan, read_questions, value_is_right

CODE = "fictional_site_code"


def question(id_, set_, pair, **changes):
    return {"id": id_, "set": set_, "pair": pair, "question_en": f"Question {id_}?", "question_zh": f"问题 {id_}？",
            "expected_value": "950 mm", "accepted_values": ["950 mm", "950"], "clause": "2.2.1", "document": CODE,
            "pdf_page": 3, **changes}


def ten(**changes):
    rows = [question(f"{s}{p}", s, p) for s in "AB" for p in range(1, 6)]
    rows[0].update(changes)
    return rows


@pytest.fixture
def write(tmp_path):
    def to_file(rows):
        path = tmp_path / "questions.json"
        path.write_text(rows if isinstance(rows, str) else json.dumps(rows), encoding="utf-8")
        return path
    return to_file


# ---------- the question file ----------
def test_a_good_file_is_read_in_the_order_of_the_pairs(write):
    rows = read_questions(write(list(reversed(ten()))), {CODE}, pages={CODE: 9})
    assert [r["id"] for r in rows] == ["A1", "A2", "A3", "A4", "A5", "B1", "B2", "B3", "B4", "B5"]
    assert read_questions(write("\ufeff" + json.dumps(ten())), {CODE}) == rows  # saved with a byte order mark


@pytest.mark.parametrize("change, problem", [
    ({"set": "C"}, "set must be A or B"),
    ({"document": "unknown"}, "unknown document"),
    ({"document": [CODE]}, "document must be text"),
    ({"pdf_page": 0}, "pdf_page must be a page number"),
    ({"pdf_page": "3"}, "pdf_page must be a page number"),
    ({"pdf_page": 99}, "after the last page (9)"),
    ({"accepted_values": []}, "accepted_values must be a list"),
    ({"accepted_values": ["900 mm"]}, "must contain expected_value"),
    ({"clause": ""}, "clause must be text"),
    ({"question_zh": None}, "question_zh must be text"),
    ({"note": "x"}, "unknown field note"),
    ({"id": "B1"}, "same id"),
    ({"pair": 2}, "every pair needs exactly one question"),
])
def test_a_wrong_entry_is_named(write, change, problem):
    with pytest.raises(QuestionFileError) as error:
        read_questions(write(ten(**change)), {CODE}, pages={CODE: 9})
    assert problem in str(error.value)


def test_missing_fields_wrong_counts_and_broken_files_are_named(write, tmp_path):
    rows = ten()
    del rows[3]["clause"]
    with pytest.raises(QuestionFileError, match=r"question 4 \(A4\): missing clause"):
        read_questions(write(rows), {CODE})
    with pytest.raises(QuestionFileError, match="set A has 4 and set B has 5 questions; each needs 5"):
        read_questions(write(ten()[1:]), {CODE})
    with pytest.raises(QuestionFileError, match="not valid JSON"):
        read_questions(write("[{"), {CODE})
    with pytest.raises(QuestionFileError, match="is missing"):
        read_questions(tmp_path / "none.json", {CODE})


def test_the_practice_questions_can_be_answered_from_the_fictional_code():
    from fmka import demo
    from fmka.statements import document_statements
    statements = document_statements(json.loads(demo.SOURCES.read_text(encoding="utf-8"))[0], demo.FOLDER)
    for q in study.load_practice():
        assert any(s.clause == q["clause"] and s.page == q["pdf_page"] and q["expected_value"] in s.text for s in statements), q["id"]


# ---------- order ----------
def halves(code):
    steps = plan(code, ten(), [question("pa", "A", 1), question("pb", "B", 1)])
    return [(s["condition"], s["question"]["set"]) for s in steps if s["practice"]], steps


def test_four_people_cover_every_order_once_and_the_fifth_starts_again():
    orders = [halves(f"P{n}")[0] for n in range(1, 6)]
    assert len({tuple(o) for o in orders[:4]}) == 4 and orders[4] == orders[0]
    for order in orders:  # everyone works once with the PDFs and once with the tool, with different questions
        assert {c for c, _ in order} == {"pdf", "tool"} and {s for _, s in order} == {"A", "B"}
    assert sum(o[0][0] == "tool" for o in orders[:4]) == 2 and sum(dict(o)["tool"] == "A" for o in orders[:4]) == 2


def test_each_half_is_one_practice_question_and_the_five_of_its_set():
    _, steps = halves("P2")
    assert [s["practice"] for s in steps] == [True] + [False] * 5 + [True] + [False] * 5
    assert [s["question"]["id"] for s in steps] == ["pa", "A1", "A2", "A3", "A4", "A5", "pb", "B1", "B2", "B3", "B4", "B5"]
    assert {s["condition"] for s in steps[:6]} == {"tool"} and [s["number"] for s in steps[1:6]] == [1, 2, 3, 4, 5]


@pytest.mark.parametrize("code", ["P0", "P100", "p1", "Anna", "P1/../x", ""])
def test_only_codes_are_accepted_never_names(code):
    with pytest.raises(ValueError):
        plan(code, ten(), [])


# ---------- right or wrong ----------
@pytest.mark.parametrize("typed, right", [("950mm", True), (" 950 MM. ", True), ("at least 950 mm", True), ("≥ 950", True),
                                          ("not less than 950mm", True), ("900 mm", False), ("1950", False), ("", False),
                                          ("950 or 900", False), ("950 millimetres", True), ("950 millimeter", True), ("950.0 mm", True), ("950mm or less", True),
                                          ("max. 950 mm", True), ("950 metres", False), ("95 mm", False)])
def test_typed_values(typed, right):
    assert value_is_right(typed, question("x", "A", 1)) is right


@pytest.mark.parametrize("typed, expected, right", [
    ("2.2.7", "2.2.7", True), ("Cl. 2.2.7a.", "2.2.7", True), ("clause 2.2.7", "2.2.7", True), ("2.2", "2.2.7", False),
    ("2.2.70", "2.2.7", False), ("Table 2.2A", "2.2", True), ("annex 3a", "Annex 3A", True), ("Annex 3B", "Annex 3A", False),
    ("page 8", "p. 8", True), ("", "2.2.7", False)])
def test_typed_clauses(typed, expected, right):
    assert clause_is_right(typed, question("x", "A", 1, clause=expected)) is right


@pytest.mark.parametrize("typed, accepted, right", [
    ("3 metres", "3 m", True), ("3.0 m", "3 m", True), ("30 m", "3 m", False), ("3.05 m", "3 m", False), ("1.20 meters", "1.2 m", True),
    ("1,000 litre", "1000 L", True), ("90 per cent", "90%", True), ("45 min", "45 minutes", True), ("4 months", "4 month", True),
    ("100 mm", "10 mm", False), ("1,2 m", "12 m", True)])
def test_units_may_be_written_out(typed, accepted, right):
    assert value_is_right(typed, question("x", "A", 1, accepted_values=[accepted])) is right


@pytest.mark.parametrize("typed, right", [
    ("PDF page 141", True), ("p. 141", True), ("141", True), ("第 141 页", True), ("3.4.1", True), ("3.4.1, p. 141", True), ("p. 141, 3.4.1", True),
    ("p. 142", False), ("3.4", False), ("4.2.1, p. 141", False), ("", False)])
def test_the_place_that_the_tool_shows_counts_when_it_does_not_read_clause_numbers(typed, right):
    """The tool shows this guide by PDF page. Without this rule the tool's own answer would be marked wrong."""
    assert clause_is_right(typed, question("x", "A", 1, clause="3.4.1", document="gm_maintainability_eb", pdf_page=141)) is right


def test_a_page_is_not_enough_where_the_tool_shows_clause_numbers():
    q = question("x", "A", 1, clause="5.2.4", document="firecode2023", pdf_page=130)
    assert clause_is_right("5.2.4", q) and not clause_is_right("p. 130", q) and not clause_is_right("130", q)


def test_the_check_command_names_questions_that_the_tool_cites_by_page(write, capsys):
    rows = ten()
    rows[2].update(document="gm_maintainability_eb", clause="3.4.1", pdf_page=141)
    study.main(["check", str(write([{**r, "document": "firecode2023"} if r["document"] == CODE else r for r in rows]))])
    out = capsys.readouterr().out
    assert "Note on A3: a document without clause numbers; the tool cites it by section and PDF page" in out


def test_the_committed_study_questions_can_be_used():
    """That no result exists yet is checked with the README (test_readme_numbers.py)."""
    rows = read_questions(study.QUESTIONS, study.official_documents()[0])
    assert len(rows) == 10
    for q in rows:
        assert value_is_right(q["expected_value"], q) and clause_is_right(q["clause"], q)


# ---------- one person's file ----------
class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def person(tmp_path):
    """Opens the same person's file again and again, as every request of the page does."""
    clock = Clock()
    steps = plan("P1", ten(), [question("pa", "A", 1), question("pb", "B", 1)])
    opened = lambda: Session("P1", steps, tmp_path, clock)
    opened.clock, opened.path = clock, tmp_path / "P1.jsonl"
    opened().start("en")
    return opened


def lines(person):
    return [json.loads(line) for line in person.path.read_text(encoding="utf-8").splitlines()]


def test_the_clock_starts_when_the_question_is_shown_and_the_answer_is_on_disk_at_once(person):
    assert person().state()["open"] is False
    person.clock.now += 60  # reading the instructions costs nothing
    person().show_next()
    person.clock.now += 12.34
    person().answer("pa", "answered", " 950 mm ", "2.2.1")
    last = lines(person)[-1]
    assert (last["event"], last["seconds"], last["value"], last["clause"], last["condition"], last["practice"]) == (
        "answer", 12.3, "950 mm", "2.2.1", "pdf", True)


def test_every_step_is_forced_to_the_disk(person, monkeypatch):
    synced = []
    monkeypatch.setattr(study.os, "fsync", lambda number: synced.append(len(lines(person))))
    person().show_next()
    person().answer("pa", "gave_up")
    assert synced == [2, 3]  # the line is in the file before the answer to the page is sent


def test_closing_the_page_loses_nothing_and_the_clock_keeps_running(person):
    person().show_next()
    person.clock.now += 100
    again = person()  # a new process that only has the file
    again.resume()
    state = again.state()
    assert state["open"] and state["question"]["id"] == "pa" and state["elapsed"] == 100
    person.clock.now += 20
    person().answer("pa", "answered", "950", "2.2.1")
    assert lines(person)[-1]["seconds"] == 120 and lines(person)[-1]["reopened"] == 1
    assert person().state()["number"] == 1 and person().state()["practice"] is False


@pytest.mark.parametrize("how", ["answered", "gave_up"])
def test_four_minutes_are_the_limit_whatever_the_page_says(person, how):
    person().show_next()
    person.clock.now += CAP_SECONDS + 0.5
    person().answer("pa", how, "950 mm", "2.2.1")
    assert (lines(person)[-1]["outcome"], lines(person)[-1]["seconds"]) == ("timed_out", CAP_SECONDS)


def test_time_that_runs_out_while_the_page_is_closed_closes_the_question(person):
    person().show_next()
    person.clock.now += 3600
    state = person().state()
    assert state["open"] is False and lines(person)[-1]["outcome"] == "timed_out" and lines(person)[-1]["seconds"] == 240


def test_an_answer_sent_twice_or_for_another_question_counts_once(person):
    person().show_next()
    person().answer("A1", "answered", "1", "1")      # not the question on the screen
    person().answer("pa", "gave_up")
    person().answer("pa", "answered", "950 mm", "2.2.1")
    assert [e["outcome"] for e in lines(person) if e["event"] == "answer"] == ["gave_up"]
    person().show_next()
    person().show_next()                              # a double click does not skip a question
    assert [e["question"] for e in lines(person) if e["event"] == "shown"] == ["pa", "A1"]


def test_after_twelve_steps_the_session_is_done(person):
    while not person().state()["done"]:
        person().show_next()
        person().answer(person().state()["question"]["id"], "gave_up")
    assert len([e for e in lines(person) if e["event"] == "answer"]) == 12
    person().show_next()
    assert person().state()["open"] is False


def test_the_page_is_told_how_the_last_question_ended(person):
    assert "last" not in person().state()
    person().show_next()
    assert "last" not in person().state()  # a question is on the screen
    person().answer("pa", "gave_up")
    assert person().state()["last"] == "gave_up"
    person().show_next()
    person.clock.now += 1000
    assert person().state()["last"] == "timed_out"


def test_a_line_cut_off_by_a_power_failure_does_not_stop_anything(person):
    person().show_next()
    person().answer("pa", "gave_up")
    text = person.path.read_text(encoding="utf-8")
    person.path.write_text(text[:-30], encoding="utf-8")  # the last line, the answer, is broken
    again = person()
    assert study.read_events(person.path)[1] == 1 and again.state()["open"] is True
    again.answer("pa", "answered", "950 mm", "2.2.1")
    events, broken = study.read_events(person.path)
    assert broken == 1 and events[-1]["value"] == "950 mm" and person().state()["open"] is False


def test_a_spelling_may_be_added_while_somebody_takes_part(person, tmp_path):
    steps = plan("P1", ten(accepted_values=["950 mm", "950", "0.95 m"]), [question("pa", "A", 1), question("pb", "B", 1)])
    assert Session("P1", steps, tmp_path).started


def test_changed_questions_are_noticed(person, tmp_path):
    for changes in ({"expected_value": "950"}, {"question_en": "Another question?"}, {"clause": "2.2.2"}):
        changed = plan("P1", ten(**changes), [question("pa", "A", 1), question("pb", "B", 1)])
        with pytest.raises(ValueError, match="changed after P1 started"):
            Session("P1", changed, tmp_path)


# ---------- through the web page ----------
@pytest.fixture
def client(monkeypatch, tmp_path, write):
    monkeypatch.setattr(study, "QUESTIONS", write(ten()))
    monkeypatch.setattr(study, "ANSWERS", tmp_path / "answers")
    monkeypatch.setattr(study, "official_documents", lambda: ({CODE}, {}))
    return TestClient(api.app)


def test_a_whole_session_never_shows_an_expected_answer_that_counts(client, tmp_path):
    client.post("/study/api/start", json={"participant": "P2", "language": "zh", "agreed": True})
    seen = []
    for step in range(12):
        shown = client.post("/study/api/next", json={"participant": "P2"})
        body = shown.json()
        assert set(body["question"]) == {"id", "question_en", "question_zh"}
        assert "950" not in shown.text and "2.2.1" not in shown.text and "4 months" not in shown.text
        after = client.post("/study/api/answer", json={"participant": "P2", "question": body["question"]["id"],
                                                       "outcome": "answered", "value": "950 mm", "clause": "2.2.1"}).json()
        assert ("practice_answer" in after) == (step in (0, 6))
        seen.append(body["condition"])
    assert seen == ["tool"] * 6 + ["pdf"] * 6 and after["done"]
    events = [json.loads(line) for line in (tmp_path / "answers" / "P2.jsonl").read_text(encoding="utf-8").splitlines()]
    assert events[0]["agreed"] is True and events[0]["language"] == "zh"
    assert not any("name" in key for e in events for key in e)


def test_consent_is_needed_and_codes_are_checked(client):
    assert client.post("/study/api/start", json={"participant": "P1", "agreed": False}).status_code == 422
    assert client.post("/study/api/start", json={"participant": "Anna", "agreed": True}).status_code == 422
    assert client.get("/study/api/state", params={"participant": "../P1"}).status_code == 422
    assert client.get("/study/api/state", params={"participant": "P1"}).json() == {"participant": "P1", "started": False}


def test_a_trial_uses_only_practice_questions_and_starts_afresh(client, tmp_path, monkeypatch):
    monkeypatch.setattr(study, "QUESTIONS", tmp_path / "not there.json")
    for _ in range(2):
        state = client.post("/study/api/start", json={"participant": "TRIAL", "agreed": True}).json()
        assert state["done"] is False and state["practice"] is True
        for _ in range(2):
            shown = client.post("/study/api/next", json={"participant": "TRIAL"}).json()
            state = client.post("/study/api/answer", json={"participant": "TRIAL", "question": shown["question"]["id"],
                                                           "outcome": "gave_up"}).json()
        assert state["done"] is True
    real = client.post("/study/api/start", json={"participant": "P1", "agreed": True})
    assert real.status_code == 409 and "is missing" in real.json()["detail"]


# ---------- the printed guides say what the program does ----------
GUIDES = {"en": ("study-guide.md", {"PDFs": "pdf", "tool": "tool"}, "questions "),
          "zh": ("study-guide.zh.md", {"只用 PDF": "pdf", "用工具": "tool"}, "")}


@pytest.mark.parametrize("language", ["en", "zh"])
def test_the_guide_has_the_same_order_and_the_same_consent_text_as_the_page(language):
    import re
    name, conditions, before = GUIDES[language]
    guide = (study.ROOT / "docs" / name).read_text(encoding="utf-8")
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in guide.splitlines() if line.strip().startswith("| P")]
    printed = {}
    for codes, *halves_ in rows:
        for code in re.findall(r"P\d", codes):
            printed[code] = tuple((conditions[re.split("[,，]", h)[0]], re.search(rf"{before}([AB])", h)[1]) for h in halves_)
    assert printed == {f"P{n}": study.ORDERS[(n - 1) % 4] for n in range(1, 7)}

    script = (study.ROOT / "src/fmka/web/study.js").read_text(encoding="utf-8")
    block = script.split("\n  zh: {")[language == "zh"].split("    consent: ")[1].split(",\n    code:")[0]
    on_page = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', block)).replace("\\n", " ")
    in_guide = " ".join(line.strip().removeprefix(">").strip() for line in guide.splitlines() if line.strip().startswith(">"))
    squeeze = lambda text: re.sub(r"\s", "", text)
    assert squeeze(on_page) == squeeze(in_guide) and len(squeeze(on_page)) > 100
    smallest = lambda people: 2 / 2 ** people  # the exact test of eval/analyse_study.py
    assert f"{smallest(4)}" in guide and f"{smallest(6):.3f}" in guide and "0.05" in guide
    assert CAP_SECONDS == 240 and {"en": "You have four minutes", "zh": "每题最多四分钟"}[language] in guide
