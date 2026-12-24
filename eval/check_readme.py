"""Check every number in the result tables and status lines of the README and docs/ against the committed result files.

No model, corpus or network is needed. Exit 1 lists each cell or phrase that differs from the JSON.
Run as `python eval/check_readme.py` (CI runs it on every push).
"""
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "eval" / "results"
STUDY = ROOT / "study" / "results.json"  # written by eval/analyse_study.py once people have taken part
README, QUOTED, SEARCH, GENERATED = FILES = (
    "README.md", "docs/quoted-answers.md", "docs/search-and-extraction.md", "docs/generated-answers.md")
NUMBER = re.compile(r"(?<![\w@.])\d[\d,]*(?:\.\d+)?")  # skips the digit in labels such as F1 or Hit@1
WORDS = {2: "two", 3: "three", 4: "four", 8: "eight"}


@lru_cache(maxsize=None)
def load(name, results):
    return json.loads((results / name).read_text(encoding="utf-8"))


def tables(text):
    """All markdown tables as (header cells, body rows of cells)."""
    out, block = [], []
    for line in text.splitlines() + [""]:
        if line.startswith("|"):
            block.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif block:
            if len(block) >= 2 and set("".join(block[1])) <= set("-: "):
                out.append((block[0], block[2:]))
            block = []
    return out


def numbers(cell):
    cell = re.sub(r"`[^`]*`", " ", cell)
    return [n.replace(",", "") for n in NUMBER.findall(cell)]


def code(cell):
    m = re.search(r"`([^`]*)`", cell)
    return m.group(1) if m else None


def f3(x):
    return f"{x:.3f}"


def draft_correct(run, split):
    return sum(1 for r in run["rows"]
               if r["split"] == split and not r["unanswerable"] and r["correct"] and r["cited_gold"])


def no_local_citation(run):
    return sum(1 for r in run["rows"] if any("no valid local citation" in p for p in r["problems"]))


def expected(results):
    """{file: (table specs, required phrases)} computed from the result files."""
    return {README: expected_readme(results), QUOTED: expected_quoted(results), SEARCH: expected_search(results),
            GENERATED: expected_generated(results)}


# ---------- quoted answers ----------
MEASURES = ("first_right", "first_three_right", "wrong_first", "nothing_shown", "correct_not_found")
TABLE_ROWS = MEASURES[:4] + ("only_among_closest", "correct_not_found")
SETS = ("dev", "tuning", "test", "test_after_fixes", "hidden", "hidden_after_fixes")
RULE_VALUES = {"text": 2, "lead": 2, "heading": 2, "title": 2, "SEARCH_BONUS": 2, "QUANTITY_BONUS": 2, "CLAUSES_SEARCHED": 0,
               "MIN_COVER": 2, "SURE_COVER": 2, "CLOSE": 2, "MAX_QUOTES": 0, "SECOND_PART": 2}


def share(c):
    """A count with its exact interval: ["19", "20", "75", "100"] for "19 of 20 (75% to 100%)"; [] when it was not counted."""
    return [str(c["k"]), str(c["n"]), f"{100 * c['low']:.0f}", f"{100 * c['high']:.0f}"] if c else []


def expected_readme(results):
    test, test_after, hidden, after = (load(f"quotes_{name}.json", results) for name in SETS[2:])
    retrieval, ext = load("qa_runs_2026-10-14.json", results)["runs"]["pre_fix"]["retrieval"], load("extraction.json", results)
    specs = [("Hidden questions", None, [[x for r in (hidden, after) for x in share(r["counts"].get(m))] for m in TABLE_ROWS])]
    words = [load(f"quotes_{name}.json", results)["word_for_word"] for name in ("dev", "tuning", "test_after_fixes", "hidden_after_fixes")]
    shown, n_ans, _, _, _ = generated_facts(results)
    documents = sum(1 for s in json.loads((ROOT / "sources.json").read_text(encoding="utf-8")) if s.get("file"))
    counts, old = after["counts"], [r["counts"]["first_right"] for r in (test, test_after)]
    on_page = counts["first_three_right"]["k"] + counts["only_among_closest"]["k"]
    assert old[0] == old[1], "the README says that the count of the old test questions did not change"
    phrases = [
        f"{len(hidden['rows'])} questions were kept hidden",
        f"for {on_page} of the {counts['first_right']['n']}.",
        f"在 {counts['first_right']['n']} 道有答案的新问题里，第一条引文答对 {counts['first_right']['k']} 道；另有 {counts['only_among_closest']['k']} 道",
        f"on {len(test['rows'])} older test questions the first quote was right for {old[0]['k']} of {old[0]['n']}, before and after",
        f"It covers {WORDS.get(documents, documents)} official documents",
        f"{WORDS.get(documents, str(documents)).capitalize()} official documents, all publicly downloadable",
        f"chance alone could explain it in 1 of {2 ** 5 // 2} cases",  # eval/analyse_study.py with five people
        f"All {sum(w['n'] for w in words)} passages" if all(w["k"] == w["n"] for w in words) else "not every passage is word for word",
        f"{shown} of {n_ans} answerable questions got a shown answer",
        f"for {round(retrieval['hybrid']['hit@1'] * n_ans)} of {n_ans} questions",
        f"found {100 * ext['test']['recall']:.0f}% of them in {ext['test']['passages']} test passages, and "
        f"{100 * ext['test']['precision']:.0f}% of what it listed was right"]
    if STUDY.exists():
        phrases.append(json.loads(STUDY.read_text(encoding="utf-8"))["in_words"][1])
    else:
        phrases += ["**Not run yet.**", "The study has not been run, and there are no results."]
    return specs, phrases


def expected_quoted(results):
    splits = [load(f"quotes_{split}.json", results) for split in ("dev", "tuning", "test")]
    sets = {name: load(f"quotes_{name}.json", results) for name in SETS}
    hidden, after = sets["hidden"], sets["hidden_after_fixes"]
    keywords = [load(f"quotes_{split}_keywords.json", results) for split in ("dev", "tuning")]
    sensitivity, read = load("quotes_sensitivity.json", results), load("statements.json", results)
    clauses = load("quotes_clauses.json", results)
    rules = {**splits[2]["rules"], **splits[2]["rules"]["WEIGHTS"]}
    specs = [
        ("Measure", None, [[x for s in sets.values() for x in share(s["counts"].get(m))] for m in TABLE_ROWS + ("right_value_highlighted",)]
         + [[x for name in SETS for x in share(clauses[name]["first"])]]),
        ("Rule", None, [[f"{rules[name]:.{digits}f}"] for name, digits in RULE_VALUES.items()]),
        ("Rule changed", None, [([] if row["rule"] in (None, "document named") else [f"{row['chosen']:g}", f"{row['value']:g}"])
                                + [str(row[split][m]) for split in ("dev", "tuning") for m in MEASURES]
                                for row in sensitivity["rows"]]),
        ("Search", None, [[str(s["counts"][m]["k"]) for s in pair for m in MEASURES] for pair in (splits[:2], keywords)]),
        ("Document", None, [[str(c["read"]), str(c["never_quoted"])] for c in read["statements"].values()])]
    places = read["places"]
    dev = splits[0]["rows"]
    covered = min(r["cover"] for r in dev if r["answerable"])
    others = sorted(r["cover"] for r in dev if not r["answerable"])
    below = max(c for c in others if c < rules["MIN_COVER"])
    tuning = [json.loads(line) for line in (ROOT / "eval" / "questions_tuning.jsonl").read_text(encoding="utf-8").splitlines()]
    near_misses, first = sum(bool(q.get("unanswerable")) for q in tuning), sum(q["id"][0] in "tn" for q in tuning)
    retrieval = load("qa_runs_2026-10-14.json", results)["runs"]["pre_fix"]["retrieval"]
    old, from_right, nothing = (a + b for a, b in (
        (clauses["dev"]["first"]["n"], clauses["test"]["first"]["n"]), (clauses["dev"]["first"]["k"], clauses["test"]["first"]["k"]),
        (splits[0]["counts"]["nothing_shown"]["k"], splits[2]["counts"]["nothing_shown"]["k"])))
    ids = lambda test, name="test": ", ".join(r["id"] for r in sets[name]["rows"] if test(r))
    wrong = lambda r: r["answerable"] and r["right"][:1] == [False]
    unsure = lambda r: r["answerable"] and any(r["closest_right"])
    questions = [json.loads(line) for line in (ROOT / "eval" / "questions_hidden.jsonl").read_text(encoding="utf-8").splitlines()]
    no_answer = [q for q in questions if not q["answerable"]]
    phrases = [f"first for {round(retrieval['hybrid']['hit@1'] * old)} of the {old} old questions. The first quote comes from a "
               f"right one for {from_right} of the {old}. For {nothing} of them the tool finds no clear match, and for "
               f"{old - from_right - nothing} it quotes another place",
               f"**Wrong first quotes among the test questions: {ids(wrong)}.**",
               f"the first quote was wrong for {ids(wrong, 'hidden')}; after the fixes for {ids(wrong, 'hidden_after_fixes')}.",
               f"**No clear match among the test questions: {ids(lambda r: r['answerable'] and not r['right'])}.**",
               f"For {after['counts']['only_among_closest']['k']} of the {after['counts']['only_among_closest']['n']} hidden questions with "
               f"an answer it now stands among the closest sentences: {ids(unsure, 'hidden_after_fixes')}.",
               f"{len(questions)} more questions. An AI assistant wrote them",
               f"{len(questions) - len(no_answer)} have an answer; {len(no_answer)} do not, and "
               f"{sum(q['type'] == 'near_miss' for q in no_answer)} of these {len(no_answer)} are near misses",
               f"`{hidden['commit'][:7]}`, before any fix",
               *(f"{c['same_title']} of {c['chapters']} in the {title}" for c, title in (
                   (read["chapter_titles"]["firecode2023"], "Fire Code"), (read["chapter_titles"]["accessibility2025"], "Accessibility Code"))),
               f"no answer: {ids(lambda r: not r['answerable'] and not r['not_found'])}.**",
               f"covers at least {f3(covered)} of every question that has an answer",
               f"it covers {', '.join(map(f3, others[:-1]))} and {f3(others[-1])}. The first limit lies between {f3(below)} and {f3(covered)}",
               f"{len(tuning)} more questions written for this step", f"{len(tuning) - near_misses} have an answer",
               f"{near_misses} are near misses", f"The first {first} were written", f"The other {len(tuning) - first} were written",
               f"{places['firecode2023']['found']} of {places['firecode2023']['references']} in the Fire Code and "
               f"{places['accessibility2025']['found']} of {places['accessibility2025']['references']} in the Accessibility Code",
               f"scored once, on {splits[2]['date']}", f"`{splits[2]['commit'][:7]}`",
               *(f"{sets[name]['word_for_word']['k']} of {sets[name]['word_for_word']['n']} ({label})" for name, label in (
                   ("dev", "development"), ("tuning", "tuning"), ("test_after_fixes", "test"), ("hidden_after_fixes", "hidden")))]
    return specs, phrases


# ---------- search, extraction, routing ----------
def expected_search(results):
    runs = load("qa_runs_2026-10-14.json", results)["runs"]
    retrieval = runs["pre_fix"]["retrieval"]
    assert all(r["retrieval"] == retrieval for r in runs.values()), "retrieval differs between the 2026-10-14 runs"
    ext, ext_v1 = load("extraction.json", results), load("extraction_v1.json", results)
    cls_old = load("classification.json", results)
    cls_new = load("classification_corrected.json", results)["results"]
    specs = [("Mode", None, [[f3(retrieval[m][k]) for k in ("hit@1", "hit@5", "mrr@20")] for m in ("bm25", "dense", "hybrid")]),
             ("Split", None, [[str(e["passages"]), f3(e["precision"]), f3(e["recall"]), f3(e["f1"])]
                              for e in (ext_v1["dev"], ext["dev"], ext["test"])])]
    tasks = ("source_document", "firecode_chapter", "accessibility_chapter")
    specs.append(("Task|TF-IDF + LR acc / macro-F1", None,
                  [[str(cls_new[t]["classes"]),
                    f3(cls_new[t]["tfidf_logreg"]["accuracy"]), f3(cls_new[t]["tfidf_logreg"]["macro_f1"]),
                    f3(cls_new[t]["embedding_logreg"]["accuracy"]), f3(cls_new[t]["embedding_logreg"]["macro_f1"])]
                   for t in tasks], 0))
    specs.append(("Task|Passages", None,
                  [[str(cls_old[t]["n"]), str(cls_old[t]["classes"]), f3(cls_old[t]["majority"]["accuracy"]),
                    f3(cls_old[t]["tfidf_logreg"]["accuracy"]), f3(cls_old[t]["tfidf_logreg"]["macro_f1"]),
                    f3(cls_old[t]["embedding_logreg"]["accuracy"]), f3(cls_old[t]["embedding_logreg"]["macro_f1"])]
                   for t in tasks]))
    n_ans, hybrid = runs["pre_fix"]["summary"]["all"]["answerable"], retrieval["hybrid"]
    phrases = [
        f"for {round(hybrid['hit@1'] * n_ans)} of the {n_ans} answerable questions (Hit@1 {f3(hybrid['hit@1'])}, "
        f"MRR@20 {f3(hybrid['mrr@20'])})",
        f"## Retrieval ({n_ans} answerable questions)",
        f"giving {cls_old['source_document']['n']:,} chunks",
        f"existing {cls_new['source_document']['n']:,}-chunk local index"]
    return specs, phrases


# ---------- generated answers ----------
def generated_facts(results):
    """(shown answers, answerable, refused, unanswerable, correct drafts per run) of the runs with the current guard."""
    qa = load("qa_runs_2026-10-14.json", results)["runs"]
    current = [qa["fix_run1"], qa["fix_run2"]]
    alls = [r["summary"]["all"] for r in current]
    shown, refused = {a["answered"] for a in alls}, {a["unanswerable_abstained"] for a in alls}
    assert len(shown) == len(refused) == 1, "the current-guard runs disagree"
    drafts = [draft_correct(r, "dev") + draft_correct(r, "test") for r in current]
    return shown.pop(), alls[0]["answerable"], refused.pop(), alls[0]["unanswerable"], drafts


def expected_generated(results):
    qa = load("qa_runs_2026-10-14.json", results)["runs"]
    runs = [qa["pre_fix"], qa["fix_run1"], qa["fix_run2"]]
    current = runs[1:]
    archived = load("qa_runs.json", results)
    guard = load("claim_guard.json", results)
    specs, answer_rows = [], []
    for run in runs:
        s = run["summary"]
        answer_rows.append([
            str(s["dev"]["answered_correct_and_cites_gold"]), str(s["test"]["answered_correct_and_cites_gold"]),
            str(s["all"]["answered_but_wrong"]),
            str(s["dev"]["withheld_unverified"]), str(s["test"]["withheld_unverified"]),
            str(s["all"]["abstained_on_answerable"]),
            str(draft_correct(run, "dev")), str(draft_correct(run, "test")),
            str(s["all"]["unanswerable_abstained"])])
    specs.append(("Guard", [r["commit"] for r in runs], answer_rows, 2))
    specs.append(("Run", [k for k in ("v1", "v2", "v3", "v4")],
                  [[str(archived[k]["summary"]["test"]["answered_correct_and_cites_gold"]),
                    str(archived[k]["summary"]["test"]["answered_but_wrong"]),
                    str(archived[k]["summary"]["all"]["unanswerable_abstained"])] for k in ("v1", "v2", "v3", "v4")], 2))
    specs.append(("Checker", None, [[str(guard[k]["summary"][f]) for f in ("incorrect_rejected", "correct_accepted",
                                                                            "correct_refused")]
                                    for k in ("baseline", "current")]))
    shown, n_ans, refused, n_un, drafts = generated_facts(results)
    dev = [r for r in runs[0]["rows"] if r["split"] == "dev"]
    a_sim = [r["top_sim"] for r in dev if not r["unanswerable"]]
    u_sim = [r["top_sim"] for r in dev if r["unanswerable"]]
    gsum = guard["current"]["summary"]
    phrases = [
        f"{shown} of {n_ans} answerable questions got a shown answer",
        f"{drafts[0]} and {drafts[1]} of the {n_ans} drafts (two runs) stated the expected values",
        f"{drafts[0]} and {drafts[1]} of the {n_ans} drafts state the expected values",
        f"of the {drafts[0]} or {drafts[1]} correct drafts passes",
        f"{refused} of {n_un} unanswerable questions were refused",
        f"## Grounded answering ({n_ans + n_un} questions)",
        f"The set has {n_ans} answerable questions and {n_un} that the corpus does not cover",
        f"### Guard at `{current[0]['commit']}`, measured 2026-10-14",
        f"Before the fix, {no_local_citation(runs[0])} of {n_ans} drafts had a statement with no valid local citation",
        f"After the fix, {no_local_citation(current[0])} and {no_local_citation(current[1])} of {n_ans} drafts "
        "still have an uncited statement",
        f"({f3(min(a_sim))}–{f3(max(a_sim))} against {f3(min(u_sim))}–{f3(max(u_sim))})",
        f"contains {gsum['incorrect_examples']} incorrect bindings, {gsum['correct_examples']} correct examples and "
        f"{WORDS.get(gsum['unscored_boundaries'], gsum['unscored_boundaries'])} unscored policy boundaries",
        f"Incorrect examples rejected / {gsum['incorrect_examples']} | Correct examples accepted / "
        f"{gsum['correct_examples']} | Correct examples refused / {gsum['correct_examples']}",
    ]
    return specs, phrases


def find_table(all_tables, key):
    want = key.split("|")
    hits = [t for t in all_tables if t[0][:len(want)] == want]
    return hits


def read_texts():
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in FILES}


def check(texts, results=RESULTS):
    """Return a list of differences between the texts {file: text} and the result files (empty when they agree)."""
    return [f"{name}: {error}" for name, (specs, phrases) in expected(results).items()
            for error in check_text(texts[name], specs, phrases)]


def check_text(text, specs, phrases):
    errors, all_tables = [], tables(text)
    for spec in specs:
        key, labels, rows = spec[:3]
        first = spec[3] if len(spec) > 3 else 1
        hits = find_table(all_tables, key)
        if len(hits) != 1:
            errors.append(f"table '{key}': found {len(hits)} tables, expected 1")
            continue
        _, body = hits[0]
        if len(body) != len(rows):
            errors.append(f"table '{key}': {len(body)} rows in the text, {len(rows)} expected")
            continue
        for i, (cells, want) in enumerate(zip(body, rows)):
            got = [n for c in cells[first:] for n in numbers(c)]
            if first == 0:  # the task label carries the class count, e.g. "(8 classes)"
                got = numbers(cells[0]) + [n for c in cells[1:] for n in numbers(c)]
            if got != want:
                errors.append(f"table '{key}' row {i + 1} ({cells[0]}): text {got}, results {want}")
            if labels is not None:
                label = code(cells[0]) or cells[0]
                if not label.startswith(labels[i]) and not labels[i].startswith(label):
                    errors.append(f"table '{key}' row {i + 1}: label {cells[0]!r}, results {labels[i]!r}")
    flat = " ".join(text.split())
    return errors + [f"phrase not found: {p!r}" for p in phrases if p not in flat]


def main():
    errors = check(read_texts())
    if errors:
        print("Numbers in the README or docs differ from the result files:")
        for e in errors:
            print("  " + e)
        return 1
    print("Numbers in the README and docs match the result files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
