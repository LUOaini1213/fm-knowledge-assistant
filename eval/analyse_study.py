"""Analyse the timing study: time per question, right and wrong answers, give-ups, and what so few people can show.

python eval/analyse_study.py      reads data/study/P*.jsonl and study/questions.json, writes study/results.json

Decided on 2026-12-24, before anyone took part:
* Main measure: seconds per question. Giving up or running out of time counts as the full 240 seconds, because the person
  did not have the answer by then.
* Second measure: the same, but a wrong answer counts as 240 seconds too. A quick wrong answer saves no time.
* An answer is right when both the value and the clause number are right.
* Only people who finished both halves are compared. Practice questions never count.
* Test: exact sign-flip permutation test on the difference of each person (PDFs minus tool), two-sided.
Changed on 2026-12-25, also before anyone took part: in a document whose clause numbers the tool does not read, the PDF
page counts as a right place in both halves; units written out ("metres") count as right. An even number of people is
recommended (4 or 6), so that each set of questions is used equally often with the tool. The report says when it is not.

The result file holds codes, times and right/wrong. It holds no names and no typed answers.
"""
import argparse
import json
import sys
from itertools import product
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fmka import study  # noqa: E402

RESULTS = ROOT / "study" / "results.json"
TOOL_FINDS = ROOT / "eval" / "results" / "quotes_study.json"  # what the tool shows for the ten questions
CONDITIONS = ("pdf", "tool")


def read_files(folder, questions, practice):
    """{code: events} of all participants, and {code: number of lines that could not be read}.

    Stops when somebody answered other questions than those in the question file: their answers cannot be scored with it.
    """
    people, broken, other = {}, {}, []
    for path in sorted(Path(folder).glob("P*.jsonl"), key=lambda p: (len(p.stem), p.stem)):
        if study.CODE.fullmatch(path.stem):
            events, lost = study.read_events(path)
            people[path.stem] = events
            if lost:
                broken[path.stem] = lost
            if events and events[0].get("questions") != study.fingerprint(study.plan(path.stem, questions, practice)):
                other.append(path.stem)
    if other:
        raise SystemExit(f"{', '.join(other)} answered another version of the questions than the one in the question file. Put that "
                         "version back, or move these files out of the folder. Two versions cannot be compared.")
    return people, broken


def read_answers(folder, questions, practice):
    """{code: [answers to the questions that count, scored]} and the lines that could not be read."""
    by_id, people = {q["id"]: q for q in questions}, {}
    files, broken = read_files(folder, questions, practice)
    for code, events in files.items():
        answers = []
        for event in events:
            if event["event"] != "answer" or event["practice"]:
                continue
            q, answered = by_id[event["question"]], event["outcome"] == "answered"
            value, clause = (answered and check(event[key], q) for key, check in (
                ("value", study.value_is_right), ("clause", study.clause_is_right)))
            answers.append({"question": q["id"], "set": q["set"], "pair": q["pair"], "condition": event["condition"],
                            "outcome": event["outcome"], "value_right": value, "clause_right": clause, "right": value and clause,
                            "seconds": event["seconds"] if answered else study.CAP_SECONDS, "reopened": event["reopened"]})
        people[code] = answers
    return people, broken


def permutation_test(differences):
    """(p, how many of the 2^n sign patterns give a mean at least as far from zero, 2^n). Exact and two-sided."""
    seen = abs(sum(differences))
    as_far = sum(abs(sum(s * d for s, d in zip(signs, differences))) >= seen - 1e-9
                 for signs in product((1, -1), repeat=len(differences)))
    return as_far / 2 ** len(differences), as_far, 2 ** len(differences)


def compare(people, seconds):
    """Mean time of each person in each condition, the paired differences and the test. seconds(answer) is the measure."""
    rows = {code: {c: mean(seconds(a) for a in answers if a["condition"] == c) for c in CONDITIONS}
            for code, answers in people.items()}
    differences = [r["pdf"] - r["tool"] for r in rows.values()]
    p, as_far, patterns = permutation_test(differences)
    return {"per_person": {code: {**{c: round(v, 1) for c, v in r.items()}, "difference": round(r["pdf"] - r["tool"], 1)}
                           for code, r in rows.items()},
            "mean": {c: round(mean(r[c] for r in rows.values()), 1) for c in CONDITIONS},
            "mean_difference": round(mean(differences), 1), "faster_with_tool": sum(d > 0 for d in differences),
            "p": round(p, 4), "patterns_as_far": as_far, "patterns": patterns, "smallest_possible_p": 2 / patterns}


def codes_to_add(finished, used):
    """The next codes that even out both the question sets and the order of the halves; [] when they are even.

    Codes that are four apart have the same order. P1 and P2 balance each other, and so do P3 and P4.
    """
    number = lambda code: int(code[1:])
    count = [sum((number(c) - 1) % 4 == kind for c in finished) for kind in range(4)]
    taken, added = {number(c) for c in used}, []
    for one, other in ((0, 1), (2, 3)):
        lacking = one if count[one] < count[other] else other
        for _ in range(abs(count[one] - count[other])):
            free = next(n for n in range(lacking + 1, 100, 4) if n not in taken)
            taken.add(free)
            added.append(free)
    return [f"P{n}" for n in sorted(added)]


def analyse(folder, questions, practice):
    everyone, broken = read_answers(folder, questions, practice)
    finished = {code: a for code, a in everyone.items() if len(a) == len(questions)}
    result = {"finished": sorted(finished, key=lambda c: int(c[1:])),
              "not_finished": {code: len(a) for code, a in everyone.items() if code not in finished}, "broken_lines": broken,
              "started_with": {c: sum(a[0]["condition"] == c for a in finished.values()) for c in CONDITIONS},
              "codes_to_add": codes_to_add(finished, everyone),
              "set_with_tool": {s: sum(any(a["set"] == s and a["condition"] == "tool" for a in person) for person in finished.values())
                                for s in "AB"}}
    if not finished:
        return result
    answers = [a for person in finished.values() for a in person]
    tally = lambda rows: {"questions": len(rows), "right": sum(a["right"] for a in rows),
                          "wrong": sum(a["outcome"] == "answered" and not a["right"] for a in rows),
                          "gave_up": sum(a["outcome"] == "gave_up" for a in rows),
                          "timed_out": sum(a["outcome"] == "timed_out" for a in rows)}
    result |= {
        "time": compare(finished, lambda a: a["seconds"]),
        "time_wrong_counts_as_cap": compare(finished, lambda a: a["seconds"] if a["right"] else study.CAP_SECONDS),
        "answers": {c: tally([a for a in answers if a["condition"] == c]) for c in CONDITIONS},
        "per_question": [{"id": q["id"], "set": q["set"], "pair": q["pair"], **{c: {
            "seconds": [a["seconds"] for a in answers if a["question"] == q["id"] and a["condition"] == c],
            "right": sum(a["right"] for a in answers if a["question"] == q["id"] and a["condition"] == c)}
            for c in CONDITIONS}} for q in questions],
        "reopened": sum(a["reopened"] > 0 for a in answers)}
    return result


def gap_in_words(gap):
    """PDFs minus tool, so a positive gap is time saved with the tool."""
    return "no difference" if abs(gap) < 0.5 else f"{abs(gap):.0f} seconds {'less' if gap > 0 else 'more'} with the tool"


def in_words(result):
    """What was found and how little it proves, in plain words."""
    n = len(result["finished"])
    left = [f"{code} stopped after {k} questions and is not counted." for code, k in result["not_finished"].items()]
    left += [f"{code}: {k} line(s) in the file could not be read and were skipped." for code, k in result["broken_lines"].items()]
    if not n:
        return ["Nobody has finished the study yet. There is nothing to report."] + left
    time, answers, second = result["time"], result["answers"], result["time_wrong_counts_as_cap"]
    cap, people, first = study.CAP_SECONDS, "person" if n == 1 else "people", result["started_with"]
    sets, found = result["set_with_tool"], json.loads(TOOL_FINDS.read_text(encoding="utf-8"))["counts"]["top_sentence_right"]
    smallest = time["smallest_possible_p"]
    side = lambda gap: 0 if abs(gap) < 0.5 else 1 if gap > 0 else -1
    lines = [
        f"{n} {people} finished the study.",
        f"On average a question took {time['mean']['pdf']:.0f} seconds with the PDFs and {time['mean']['tool']:.0f} seconds with the "
        f"tool: {gap_in_words(time['mean_difference'])}. A question that was given up or ran out of time counts as {cap} seconds.",
        f"If a wrong answer counts as {cap} seconds too: {second['mean']['pdf']:.0f} seconds with the PDFs and "
        f"{second['mean']['tool']:.0f} seconds with the tool, {gap_in_words(second['mean_difference'])}."
        + (" The two measures do not agree. Do not report the first one alone."
           if side(second["mean_difference"]) != side(time["mean_difference"]) else ""),
        *(f"Right answers {name}: {answers[c]['right']} of {answers[c]['questions']} "
          f"(wrong {answers[c]['wrong']}, given up {answers[c]['gave_up']}, out of time {answers[c]['timed_out']})."
          for c, name in (("pdf", "with the PDFs"), ("tool", "with the tool"))),
        f"{time['faster_with_tool']} of {n} were faster with the tool.",
        f"Could this be chance? If the tool made no difference, a gap at least this large would still appear in "
        f"{time['patterns_as_far']} of {time['patterns']} cases (p = {time['p']:.3f}; p = {second['p']:.3f} if wrong answers count as "
        f"{cap} seconds).",
        f"Order: {first['pdf']} of {n} started with the PDFs and {first['tool']} with the tool. "
        + ("Both orders are equally frequent." if first["pdf"] == first["tool"] else
           "People get faster with practice, so the half that comes second has an advantage. Here that helps "
           f"{'the tool' if first['pdf'] > first['tool'] else 'the PDFs'} a little."),
        f"Question sets: set A was answered with the tool by {sets['A']} of {n} and set B by {sets['B']}. "
        + ("Both sets were used equally often with the tool." if sets["A"] == sets["B"] else
           "One set can be easier than the other, so the comparison can lean to one side. "
           + (f"The number of people is odd ({n}). " if n % 2 else "")).strip(),
        *([f"To even this out, let {len(more)} more {'person' if len(more) == 1 else 'people'} take part, with the code{'s' * (len(more) > 1)} "
           f"{' and '.join(more)}. Codes that are four apart have the same order."] if (more := result["codes_to_add"]) else []),
        f"How little this can prove: with {n} {people} the smallest possible p is {smallest:.4f}. "
        + ("Even if everybody had been faster with the tool, the result would not reach the usual limit of 0.05. "
           if smallest > 0.05 else "")
        + "The people were asked to take part, not drawn at random, and each question was asked in one wording only. "
          "Read the numbers as a first impression, not as proof.",
        f"What this does not measure: the first sentence that the tool shows holds the answer for {found['k']} of the {found['n']} questions. "
        "With questions that it misses, people would lose time."]
    if result["reopened"]:
        lines.append(f"The page was opened again during {result['reopened']} questions. The clock kept running.")
    return lines + left


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--answers", default=study.ANSWERS)
    parser.add_argument("--questions", default=study.QUESTIONS)
    parser.add_argument("--out", default=RESULTS)
    args = parser.parse_args(argv)
    if not Path(args.questions).exists():
        raise SystemExit(f"There is no study yet: {Path(args.questions).name} is missing (format: study/README.md).")
    questions = json.loads(Path(args.questions).read_text(encoding="utf-8-sig"))
    result = analyse(args.answers, questions, study.load_practice())
    print("\n".join(in_words(result)))
    if not result["finished"]:
        return result
    print("\nSeconds per question (mean of five)      PDFs    tool    difference")
    for code, row in result["time"]["per_person"].items():
        print(f"{code:36s} {row['pdf']:8.1f}{row['tool']:8.1f}{row['difference']:14.1f}")
    print("\nTyped answers that did not match, to check by hand. If one is right but spelled differently, add the spelling to "
          "accepted_values and run this again:")
    for code in result["finished"]:
        for event in study.read_events(Path(args.answers) / f"{code}.jsonl")[0]:
            q = next((q for q in questions if q["id"] == event.get("question")), None)
            if event["event"] == "answer" and event["outcome"] == "answered" and not event["practice"] and not (
                    study.value_is_right(event["value"], q) and study.clause_is_right(event["clause"], q)):
                print(f"  {code} {q['id']}: typed {event['value']!r}, clause {event['clause']!r}; expected {q['expected_value']!r}, "
                      f"clause {q['clause']!r}")
    Path(args.out).write_text(json.dumps({**result, "in_words": in_words(result)}, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("written:", args.out)
    return result


if __name__ == "__main__":
    main()
