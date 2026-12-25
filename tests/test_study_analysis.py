"""The analysis of the timing study, on made-up sessions. No study has been run; nothing here is a result."""
import importlib.util
import json
from pathlib import Path

import pytest

from fmka import study
from fmka.study import Session, plan
from test_study import Clock, question, ten

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("analyse_study", ROOT / "eval" / "analyse_study.py")
study_analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study_analysis)


PRACTICE = [question("pa", "A", 1), question("pb", "B", 1)]


def analyse(folder, questions=None):
    return study_analysis.analyse(folder, questions or ten(), PRACTICE)


def run_script(tmp_path, monkeypatch):
    """The whole command, with the made-up question file."""
    monkeypatch.setattr(study, "load_practice", lambda: PRACTICE)
    (tmp_path / "questions.json").write_text(json.dumps(ten()), encoding="utf-8")
    study_analysis.main(["--answers", str(tmp_path), "--questions", str(tmp_path / "questions.json"), "--out", str(tmp_path / "r.json")])


def take_part(folder, code, seconds, outcomes=None, stop_after=12):
    """One made-up person: seconds[condition] per question; outcomes[question id] = (outcome, value, clause)."""
    clock = Clock()
    steps = plan(code, ten(), PRACTICE)
    session = Session(code, steps, folder, clock)
    session.start("en")
    for step in steps[:stop_after]:
        session.show_next()
        clock.now += seconds[step["condition"]]
        outcome, value, clause = (outcomes or {}).get(step["question"]["id"], ("answered", "950 mm", "2.2.1"))
        session.answer(step["question"]["id"], outcome, value, clause)


def test_permutation_test_is_exact():
    assert study_analysis.permutation_test([5, 5, 5, 5, 5]) == (2 / 32, 2, 32)       # the smallest p five people can give
    assert study_analysis.permutation_test([1, -1]) == (1.0, 4, 4)
    assert study_analysis.permutation_test([3, 2, 1, -1]) == (6 / 16, 6, 16)          # counted by hand: |sum| >= 5
    assert study_analysis.permutation_test([-5, -5, -5]) == (2 / 8, 2, 8)              # two-sided


def test_times_differences_and_words(tmp_path):
    for n, tool in enumerate((40, 50, 60, 70, 80), start=1):
        take_part(tmp_path, f"P{n}", {"pdf": 100, "tool": tool})
    result = analyse(tmp_path)
    assert result["time"]["mean"] == {"pdf": 100, "tool": 60} and result["time"]["mean_difference"] == 40
    assert result["time"]["per_person"]["P2"] == {"pdf": 100, "tool": 50, "difference": 50}
    assert (result["time"]["faster_with_tool"], result["time"]["p"], result["time"]["patterns_as_far"]) == (5, 0.0625, 2)
    text = " ".join(study_analysis.in_words(result))
    assert "5 people finished the study." in text and "40 seconds less with the tool" in text
    assert "smallest possible p is 0.0625" in text and "would not reach the usual limit of 0.05" in text
    assert "not as proof" in text


def test_giving_up_early_does_not_look_fast(tmp_path):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": 10}, {q: ("gave_up", "", "") for q in ("B1", "B2", "B3", "B4", "B5")})
    result = analyse(tmp_path)
    assert result["time"]["per_person"]["P1"]["tool"] == 240
    assert result["answers"]["tool"] == {"questions": 5, "right": 0, "wrong": 0, "gave_up": 5, "timed_out": 0}


def test_a_quick_wrong_answer_saves_no_time_in_the_second_measure(tmp_path):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": 20}, {"B1": ("answered", "900 mm", "2.2.1"), "B2": ("answered", "950 mm", "2.2")})
    result = analyse(tmp_path)
    assert result["time"]["per_person"]["P1"]["tool"] == 20
    assert result["time_wrong_counts_as_cap"]["per_person"]["P1"]["tool"] == (2 * 240 + 3 * 20) / 5
    assert result["answers"]["tool"]["right"] == 3 and result["answers"]["tool"]["wrong"] == 2


@pytest.mark.parametrize("tool, words", [(60, "40 seconds less with the tool"), (130, "30 seconds more with the tool"), (100, "no difference")])
def test_the_direction_is_said_in_words(tmp_path, tool, words):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": tool})
    lines = study_analysis.in_words(analyse(tmp_path))
    assert words in lines[1] and lines[2].startswith("If a wrong answer counts as 240 seconds too") and words in lines[2]


def test_practice_questions_and_unfinished_people_do_not_count(tmp_path):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": 50}, {"pa": ("gave_up", "", "")})
    take_part(tmp_path, "P2", {"pdf": 1, "tool": 200}, stop_after=8)
    (tmp_path / "TRIAL.jsonl").write_text("not read", encoding="utf-8")
    result = analyse(tmp_path)
    assert result["finished"] == ["P1"] and result["not_finished"] == {"P2": 6}
    assert result["time"]["mean"] == {"pdf": 100, "tool": 50} and result["answers"]["pdf"]["questions"] == 5
    assert "P2 stopped after 6 questions and is not counted." in study_analysis.in_words(result)


def test_no_people_no_result(tmp_path, capsys, monkeypatch):
    with pytest.raises(SystemExit, match="There is no study yet"):
        study_analysis.main(["--questions", str(tmp_path / "none.json")])
    run_script(tmp_path, monkeypatch)
    assert "Nobody has finished the study yet" in capsys.readouterr().out and not (tmp_path / "r.json").exists()


def test_equal_times_are_not_faster(tmp_path):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": 100})
    assert analyse(tmp_path)["time"]["faster_with_tool"] == 0


def test_fast_wrong_answers_cannot_open_the_report_as_a_success(tmp_path):
    """Everybody gives up with the PDFs and types something wrong in 15 seconds with the tool."""
    wrong = {f"{s}{n}": ("answered", "1 mm", "9.9") for s in "AB" for n in range(1, 6)}
    take_part(tmp_path, "P1", {"pdf": 15, "tool": 15}, {**wrong, **{f"A{n}": ("gave_up", "", "") for n in range(1, 6)}})
    lines = study_analysis.in_words(analyse(tmp_path))
    assert "225 seconds less with the tool" in lines[1] and "ran out of time counts as 240 seconds" in lines[1]
    assert "no difference" in lines[2] and "do not agree" in lines[2]
    take_part(tmp_path, "P2", {"pdf": 100, "tool": 50})
    assert "do not agree" not in study_analysis.in_words(analyse(tmp_path))[2]


def test_the_report_says_whom_the_order_helps(tmp_path):
    for n in range(1, 6):
        take_part(tmp_path, f"P{n}", {"pdf": 100, "tool": 100})
    text = " ".join(study_analysis.in_words(analyse(tmp_path)))
    assert "3 of 5 started with the PDFs and 2 with the tool" in text and "that helps the tool a little" in text
    assert "set A was answered with the tool by 2 of 5 and set B by 3" in text and "The number of people is odd (5)." in text
    assert "let 1 more person take part, with the code P6." in text and "holds the answer for 10 of the 10 questions" in text
    (tmp_path / "P5.jsonl").unlink()
    text = " ".join(study_analysis.in_words(analyse(tmp_path)))
    assert "Both orders are equally frequent" in text and "Both sets were used equally often with the tool." in text and "odd" not in text
    (tmp_path / "P4.jsonl").unlink()
    (tmp_path / "P1.jsonl").unlink()  # an even number, but both had set A with the tool
    text = " ".join(study_analysis.in_words(analyse(tmp_path)))
    assert "set A was answered with the tool by 2 of 2 and set B by 0" in text and "can lean to one side" in text and "odd" not in text


@pytest.mark.parametrize("finished, stopped, add", [
    ("P1 P2 P3 P4", "", []), ("P1 P3 P4", "P2", ["P6"]), ("P1 P3 P4 P5", "P2", ["P6", "P10"]), ("P1 P2 P4", "P3", ["P7"]), ("P1 P2 P3 P4 P5", "", ["P6"]),
    ("P1 P2 P3 P4 P5 P6", "", []), ("P1 P3", "", ["P2", "P4"]), ("P1 P2 P3 P4 P6", "P5", ["P9"])])
def test_the_code_for_a_new_person_evens_out_sets_and_order(finished, stopped, add):
    """Going on with the next number spoils the balance: without P2, code P5 gives set A to 1 person with the tool and set B to 3."""
    finished = finished.split()
    assert study_analysis.codes_to_add(finished, finished + stopped.split()) == add
    orders = [study.ORDERS[(int(c[1:]) - 1) % 4] for c in finished + add]
    assert sum(first[0] == "pdf" for first, _ in orders) * 2 == len(orders)
    assert sum(("tool", "A") in halves for halves in orders) * 2 == len(orders)


def test_answers_to_another_version_of_the_questions_stop_the_analysis(tmp_path):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": 50})
    with pytest.raises(SystemExit, match="P1 answered another version"):
        analyse(tmp_path, ten(question_en="A different question?"))
    assert analyse(tmp_path, ten(accepted_values=["950 mm", "95 cm"]))["finished"] == ["P1"]  # a new spelling is no new version


def test_a_cut_off_line_is_skipped_and_named(tmp_path):
    for code in ("P1", "P2"):
        take_part(tmp_path, code, {"pdf": 100, "tool": 50})
    path = tmp_path / "P2.jsonl"
    path.write_text(path.read_text(encoding="utf-8")[:-30], encoding="utf-8")
    result = analyse(tmp_path)
    assert result["finished"] == ["P1"] and result["not_finished"] == {"P2": 9}
    assert "P2: 1 line(s) in the file could not be read and were skipped." in study_analysis.in_words(result)


def test_the_result_file_has_no_typed_answers_but_the_screen_lists_them_for_checking(tmp_path, capsys, monkeypatch):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": 50}, {"A3": ("answered", "95 centimetres", "2.2.1")})
    run_script(tmp_path, monkeypatch)
    assert "P1 A3: typed '95 centimetres'" in capsys.readouterr().out
    saved = (tmp_path / "r.json").read_text(encoding="utf-8")
    assert "centimetres" not in saved and json.loads(saved)["finished"] == ["P1"]


def test_the_result_does_not_depend_on_the_order_of_the_halves(tmp_path):
    """P1 starts with the PDFs, P2 with the tool; the same times must give the same difference."""
    for code in ("P1", "P2", "P3", "P4"):
        take_part(tmp_path, code, {"pdf": 90, "tool": 60})
    people = analyse(tmp_path)["time"]["per_person"]
    assert {row["difference"] for row in people.values()} == {30}


@pytest.mark.parametrize("n, sentence", [(6, "smallest possible p is 0.0312"), (1, "1 person the smallest possible p is 1.0000")])
def test_the_warning_fits_the_number_of_people(tmp_path, n, sentence):
    for k in range(1, n + 1):
        take_part(tmp_path, f"P{k}", {"pdf": 90, "tool": 60})
    text = " ".join(study_analysis.in_words(analyse(tmp_path)))
    assert sentence in text and ("would not reach" in text) == (n < 6)
