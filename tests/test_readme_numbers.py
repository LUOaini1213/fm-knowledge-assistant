"""The number check agrees with the committed results and catches every changed cell, row or status line."""
import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_readme", ROOT / "eval" / "check_readme.py")
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)
TEXTS = cr.read_texts()


def changed(name, old, new):
    assert TEXTS[name].count(old) >= 1, old
    return {**TEXTS, name: TEXTS[name].replace(old, new, 1)}


def test_readme_and_docs_match_results():
    assert cr.check(TEXTS) == []


@pytest.mark.parametrize("name,old,new", [
    (cr.SEARCH, "| **Hybrid (RRF)** | **0.900** |", "| **Hybrid (RRF)** | **0.925** |"),                    # retrieval table
    (cr.SEARCH, "| **0.943** | **0.717** | **0.815** |", "| **0.943** | **0.717** | **0.851** |"),          # extraction
    (cr.SEARCH, "| 0.836 / 0.809 |", "| 0.836 / 0.890 |"),                                                  # corrected classes
    (cr.SEARCH, "acc 0.996 / F1 0.975", "acc 0.996 / F1 0.957"),                                            # archived classes
    (cr.SEARCH, "giving 2,180 chunks", "giving 2,200 chunks"),
    (cr.GENERATED, "| 1 | 0 / 0 | 0 | 18 / 19 | 3 | 17 / 16 | 8 |", "| 1 | 0 / 0 | 0 | 18 / 19 | 3 | 18 / 16 | 8 |"),  # answer runs
    (cr.GENERATED, "| `e091712` (measured 2026-10-14) | 1 |", "| `f00ba12` (measured 2026-10-14) | 1 |"),   # run label
    (cr.GENERATED, "| v3 |", "| v5 |"),                                                                     # archived label
    (cr.GENERATED, "| 18 | 2 | 8 |", "| 19 | 2 | 8 |"),                                                     # archived answers
    (cr.GENERATED, "| Current quantity/citation guard | 34 | 24 | 0 |", "| Current quantity/citation guard | 33 | 24 | 0 |"),
    (cr.GENERATED, "33 and 34 of the 40 drafts (two runs)", "34 and 34 of the 40 drafts (two runs)"),       # status line
    (cr.GENERATED, "0 of 40 answerable questions got a shown answer", "2 of 40 answerable questions got a shown answer"),
    (cr.GENERATED, "(0.689–0.893 against 0.683–0.741)", "(0.689–0.893 against 0.693–0.741)"),
    (cr.README, "0 of 40 answerable questions got a shown answer", "2 of 40 answerable questions got a shown answer"),
    (cr.README, "found 72% of them in 20 test passages", "found 82% of them in 20 test passages"),
    (cr.README, "and 94% of what it listed was right", "and 99% of what it listed was right"),
    (cr.README, "**65 new questions** were", "**66 new questions** were"),
    (cr.README, "50 have an answer in the documents and 15 do not", "51 have an answer in the documents and 14 do not"),
    (cr.README, "on 2026-12-25, with the code of commit `afac50f`", "on 2026-12-25, with the code of commit `afac50e`"),
    (cr.README, "29 of the 65 ask for a fact", "9 of the 65 ask for a fact"),
    (cr.README, "5 of 16 were wrong", "3 of 16 were wrong"),
    (cr.README, "sure and right for 5; now for 15 (better for 11, worse for 1)", "sure and right for 5; now for 15 (better for 11, worse for 0)"),
    (cr.README, "right for 21 instead of 17", "right for 21 instead of 7"),
    (cr.README, "now give 16 of 50 sure and right and 6 of 50 wrong", "now give 26 of 50 sure and right and 6 of 50 wrong"),
    (cr.README, "全部 50 道题里，有 28 道", "全部 50 道题里，有 38 道"),
    (cr.README, "All 455 passages", "All 469 passages"),
    (cr.README, "The index is 25 MB", "The index is 12 MB"),
    (cr.README, "the search model (bge-small, 133 MB,", "the search model (bge-small, 13 MB,"),
    (cr.QUOTED, "**The wrong first quotes:** k05, k10,", "**The wrong first quotes:** k10,"),
    (cr.QUOTED, "160 of 160 at the scoring and 164 of 164", "160 of 160 at the scoring and 163 of 164"),
    (cr.QUOTED, "10 such places are left", "No such places are left"),
    (cr.MATCHING, "missed it: 11 of 16", "just kept it: 11 of 16"),
    (cr.MATCHING, "1 of 15 questions without an answer got one", "3 of 15 questions without an answer got one"),
    (cr.MATCHING, "as many wrong ones (18 against 18)", "as many wrong ones (17 against 18)"),
    (cr.MATCHING, "more than 8 seconds for 26 of the 237 questions", "more than 8 seconds for 6 of the 237 questions"),
    (cr.STUDY_GUIDE, "for 10 of the 10 questions", "for 9 of the 10 questions"),
    (cr.STUDY_GUIDE_ZH, "十道题里有 10 道", "十道题里有 9 道"),
    (cr.STUDY_TEXT, "for 10 of the 10 questions", "for 9 of the 10 questions"),
    (cr.README, "explain it in 1 of 8 cases, with six in 1 of 32", "explain it in 1 of 80 cases, with six in 1 of 32"),
    (cr.QUOTED, "11 of 11 in the Fire Code", "11 of 12 in the Fire Code"),
    (cr.QUOTED, "455 of 455 passages", "454 of 455 passages"),
    (cr.MATCHING, "everyday answers and", "everyday replies and"),
    (cr.BY_WORDS, "after the fixes for h07.", "after the fixes for none."),
    (cr.BY_WORDS, "closest sentences: h01, h03,", "closest sentences: h01, h02,"),
    (cr.BY_WORDS, "96 of 96 (hidden)", "95 of 96 (hidden)"),
    (cr.BY_WORDS, "28 have an answer; 8 do not", "30 have an answer; 6 do not"),
    (cr.README, "for 36 of 40 questions", "for 37 of 40 questions"),
    (cr.README, "Eight official documents", "Nine official documents"),
    (cr.README, "**Not run yet.**", "It saved 40 seconds per question."),                                   # no study has been run
    (cr.README, "The study has not been run, and there are no results.", "The study went well."),
])
def test_changed_number_is_reported(name, old, new):
    assert cr.check(changed(name, old, new)), f"not caught: {old!r} -> {new!r}"


def test_every_number_in_every_checked_table_is_pinned():
    """Change each number in turn, one digit at a time."""
    tried = 0
    for name, (specs, phrases) in cr.expected(cr.RESULTS).items():
        for key, _, _, *first in specs:
            _, body = cr.find_table(cr.tables(TEXTS[name]), key)[0]
            for cells in body:
                for column in range(first[0] if first else 1, len(cells)):
                    for number in re.finditer(r"\d+(?:\.\d+)?", re.sub(r"`[^`]*`|F1", lambda m: "~" * len(m[0]), cells[column])):
                        other = str((int(number[0][-1]) + 1) % 10)
                        cell = cells[column][:number.end() - 1] + other + cells[column][number.end():]
                        line = "| " + " | ".join(cells) + " |"
                        text = changed(name, line, line.replace(cells[column], cell))[name]
                        assert cr.check_text(text, specs, phrases), (name, key, cells, number[0])
                        tried += 1
    assert tried > 200


def test_extra_table_row_is_reported():
    row = "| v4 | tokenizer"
    text = TEXTS[cr.GENERATED]
    i = text.index(row)
    line = text[i:text.index("\n", i) + 1]
    assert cr.check(changed(cr.GENERATED, line, line + line.replace("v4", "v5")))


def test_once_the_study_has_been_run_the_readme_must_give_its_result(tmp_path, monkeypatch):
    (tmp_path / "results.json").write_text(json.dumps({"in_words": ["5 people finished.", "One question took ..."]}))
    monkeypatch.setattr(cr, "STUDY", tmp_path / "results.json")
    assert [error for error in cr.check(TEXTS) if "One question took" in error] and len(cr.check(TEXTS)) == 1


# ---------- the result of the final questions ----------
def answers(*right):
    """Rows of questions with an answer: True for a right first quote, None for a question that the tool was not sure about."""
    return [{"answerable": True, "right": [] if r is None else [r], "closest_right": []} for r in right] + [{"answerable": False}]


def test_versions_are_compared_question_by_question():
    before, after = answers(True, False, None, None, None, None, True), answers(True, True, True, True, True, True, None)
    assert cr.paired(before, after, cr.SURE_AND_RIGHT) == (5, 1, 2 * (1 + 6) / 2 ** 6)
    assert cr.paired(before, before, cr.SURE_AND_RIGHT) == (0, 0, 1.0)


def test_the_only_scoring_that_counts_is_not_the_one_after_the_fixes(tmp_path):
    """The README must give the first scoring as the result, also when a later one is better."""
    results = tmp_path / "results"
    shutil.copytree(cr.RESULTS, results)
    later = json.loads((results / "quotes_final_after_fixes.json").read_text(encoding="utf-8"))
    (results / "quotes_final.json").write_text(json.dumps(later), encoding="utf-8")
    with pytest.raises(AssertionError, match="frozen version is not the one that was scored"):
        cr.check(TEXTS, results)


def test_a_changed_limit_after_the_scoring_is_reported(tmp_path):
    results = tmp_path / "results"
    shutil.copytree(cr.RESULTS, results)
    for name in ("quotes_final_after_fixes.json", *(f"quotes_{s}.json" for s in cr.SETS)):
        later = json.loads((results / name).read_text(encoding="utf-8"))
        later["rules"]["meaning"]["SURE"] = 1.05
        (results / name).write_text(json.dumps(later), encoding="utf-8")
    with pytest.raises(AssertionError, match="changed after the final scoring"):
        cr.check(TEXTS, results)
