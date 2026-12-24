"""The analysis of the timing study, on made-up sessions. No study has been run; nothing here is a result."""
import importlib.util
import json
from pathlib import Path

import pytest

from fmka.study import Session, plan
from test_study import Clock, question, ten

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("analyse_study", ROOT / "eval" / "analyse_study.py")
study_analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study_analysis)


def take_part(folder, code, seconds, outcomes=None, stop_after=12):
    """One made-up person: seconds[condition] per question; outcomes[question id] = (outcome, value, clause)."""
    clock = Clock()
    steps = plan(code, ten(), [question("pa", "A", 1), question("pb", "B", 1)])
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
    result = study_analysis.analyse(tmp_path, ten())
    assert result["time"]["mean"] == {"pdf": 100, "tool": 60} and result["time"]["mean_difference"] == 40
    assert result["time"]["per_person"]["P2"] == {"pdf": 100, "tool": 50, "difference": 50}
    assert (result["time"]["faster_with_tool"], result["time"]["p"], result["time"]["patterns_as_far"]) == (5, 0.0625, 2)
    text = " ".join(study_analysis.in_words(result))
    assert "5 people finished the study." in text and "40 seconds less with the tool" in text
    assert "smallest possible p is 0.0625" in text and "would not reach the usual limit of 0.05" in text
    assert "not as proof" in text


def test_giving_up_early_does_not_look_fast(tmp_path):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": 10}, {q: ("gave_up", "", "") for q in ("B1", "B2", "B3", "B4", "B5")})
    result = study_analysis.analyse(tmp_path, ten())
    assert result["time"]["per_person"]["P1"]["tool"] == 240
    assert result["answers"]["tool"] == {"questions": 5, "right": 0, "wrong": 0, "gave_up": 5, "timed_out": 0}


def test_a_quick_wrong_answer_saves_no_time_in_the_second_measure(tmp_path):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": 20}, {"B1": ("answered", "900 mm", "2.2.1"), "B2": ("answered", "950 mm", "2.2")})
    result = study_analysis.analyse(tmp_path, ten())
    assert result["time"]["per_person"]["P1"]["tool"] == 20
    assert result["time_wrong_counts_as_cap"]["per_person"]["P1"]["tool"] == (2 * 240 + 3 * 20) / 5
    assert result["answers"]["tool"]["right"] == 3 and result["answers"]["tool"]["wrong"] == 2


@pytest.mark.parametrize("tool, words", [(60, "40 seconds less with the tool"), (130, "30 seconds more with the tool"), (100, "no difference")])
def test_the_direction_is_said_in_words(tmp_path, tool, words):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": tool})
    lines = study_analysis.in_words(study_analysis.analyse(tmp_path, ten()))
    assert words in lines[1] and any(line.startswith("If every wrong answer") and words in line for line in lines)


def test_practice_questions_and_unfinished_people_do_not_count(tmp_path):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": 50}, {"pa": ("gave_up", "", "")})
    take_part(tmp_path, "P2", {"pdf": 1, "tool": 200}, stop_after=8)
    (tmp_path / "TRIAL.jsonl").write_text("not read", encoding="utf-8")
    result = study_analysis.analyse(tmp_path, ten())
    assert result["finished"] == ["P1"] and result["not_finished"] == {"P2": 6}
    assert result["time"]["mean"] == {"pdf": 100, "tool": 50} and result["answers"]["pdf"]["questions"] == 5
    assert "P2 stopped after 6 questions and is not counted." in study_analysis.in_words(result)


def test_no_people_no_result(tmp_path, capsys):
    (tmp_path / "questions.json").write_text(json.dumps(ten()), encoding="utf-8")
    study_analysis.main(["--answers", str(tmp_path), "--questions", str(tmp_path / "questions.json"), "--out", str(tmp_path / "r.json")])
    assert "Nobody has finished the study yet" in capsys.readouterr().out and not (tmp_path / "r.json").exists()


def test_the_result_file_has_no_typed_answers_but_the_screen_lists_them_for_checking(tmp_path, capsys):
    take_part(tmp_path, "P1", {"pdf": 100, "tool": 50}, {"A3": ("answered", "95 centimetres", "2.2.1")})
    (tmp_path / "questions.json").write_text(json.dumps(ten()), encoding="utf-8")
    study_analysis.main(["--answers", str(tmp_path), "--questions", str(tmp_path / "questions.json"), "--out", str(tmp_path / "r.json")])
    assert "P1 A3: typed '95 centimetres'" in capsys.readouterr().out
    saved = (tmp_path / "r.json").read_text(encoding="utf-8")
    assert "centimetres" not in saved and json.loads(saved)["finished"] == ["P1"]


def test_the_result_does_not_depend_on_the_order_of_the_halves(tmp_path):
    """P1 starts with the PDFs, P2 with the tool; the same times must give the same difference."""
    for code in ("P1", "P2", "P3", "P4"):
        take_part(tmp_path, code, {"pdf": 90, "tool": 60})
    people = study_analysis.analyse(tmp_path, ten())["time"]["per_person"]
    assert {row["difference"] for row in people.values()} == {30}


@pytest.mark.parametrize("n, sentence", [(6, "smallest possible p is 0.0312"), (1, "1 person the smallest possible p is 1.0000")])
def test_the_warning_fits_the_number_of_people(tmp_path, n, sentence):
    for k in range(1, n + 1):
        take_part(tmp_path, f"P{k}", {"pdf": 90, "tool": 60})
    text = " ".join(study_analysis.in_words(study_analysis.analyse(tmp_path, ten())))
    assert sentence in text and ("would not reach" in text) == (n < 6)
