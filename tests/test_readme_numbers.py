"""The number check agrees with the committed results and catches every changed cell, row or status line."""
import importlib.util
import json
import re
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
    (cr.README, "as unsure, for 19 of the 28.", "as unsure, for 25 of the 28."),
    (cr.README, "第一条引文答对 6 道", "第一条引文答对 16 道"),
    (cr.README, "was right for 11 of 20, before and after", "was right for 14 of 20, before and after"),
    (cr.README, "All 375 passages", "All 385 passages"),
    (cr.README, "chance alone could explain it in 1 of 16 cases", "chance alone could explain it in 1 of 160 cases"),
    (cr.README, "36 questions were kept hidden", "46 questions were kept hidden"),
    (cr.QUOTED, "after the fixes for h07.", "after the fixes for none."),
    (cr.QUOTED, "closest sentences: h01, h03,", "closest sentences: h01, h02,"),
    (cr.QUOTED, "11 of 11 in the Fire Code", "11 of 12 in the Fire Code"),
    (cr.QUOTED, "96 of 96 (hidden)", "95 of 96 (hidden)"),
    (cr.QUOTED, "28 have an answer; 8 do not", "30 have an answer; 6 do not"),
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
    for name, (specs, _) in cr.expected(cr.RESULTS).items():
        for key, _, _, *first in specs:
            _, body = cr.find_table(cr.tables(TEXTS[name]), key)[0]
            for cells in body:
                for column in range(first[0] if first else 1, len(cells)):
                    for number in re.finditer(r"\d+(?:\.\d+)?", re.sub(r"`[^`]*`|F1", lambda m: "~" * len(m[0]), cells[column])):
                        other = str((int(number[0][-1]) + 1) % 10)
                        cell = cells[column][:number.end() - 1] + other + cells[column][number.end():]
                        line = "| " + " | ".join(cells) + " |"
                        assert cr.check(changed(name, line, line.replace(cells[column], cell))), (name, key, cells, number[0])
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
