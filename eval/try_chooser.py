"""An experiment, not part of the tool: does a small language model that checks the ranking earn its place?

python eval/try_chooser.py ask qwen3.5:4b     asks the model once for every development question (needs Ollama; about 30 minutes)
python eval/try_chooser.py                    compares the ranking alone with the ranking and the model, from the saved answers

The model gets the question and the ten best places and returns one number, never text. The rule that decides was fixed
before the first trial: docs/match-by-meaning.md, "A language model as chooser". The time was not met reliably, so the tool
does not use a chooser. The saved file eval/results/chooser.json holds numbers only.
"""
import datetime
import json
import sys
import time
from pathlib import Path

import numpy as np
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_matching import EVERYDAY, OLDER, SETS  # noqa: E402
from eval_quotes import RESULTS, commit, is_right, load_questions, write  # noqa: E402

from fmka import meaning, quote as rules  # noqa: E402

FILE, PLACES, URL = RESULTS / "chooser.json", 10, "http://127.0.0.1:11434/api/chat"
TASK = ("You help an engineer to find the right sentence in building codes. You get a question and numbered sentences from the codes. "
        "Reply with the number of the sentence that directly answers the question, with the value or rule that was asked for, for the "
        "thing and the case that the question is about. If no sentence answers it, reply 0. Many questions have no answer in the list.")
ANSWER = {"type": "object", "properties": {"number": {"type": "integer"}}, "required": ["number"]}


def as_line(number, q):
    """One place in few words: the last title above it, the end of its lead-in and the start of the sentence."""
    title = (q["heading"] or "").split(" > ")[-1].partition(" ")[2][:70]
    lead = " / ".join(words for _, words in q["lead"])[-110:]
    return f"[{number}] ({title}) {lead + ': ' if lead else ''}{q['sentences'][0]['text'][:240]}"


def pick(name, question, places):
    """The number of the place that the model picks, counted from 1; 0 for none of them; None without a usable reply."""
    lines = "\n".join(as_line(n, q) for n, q in enumerate(places, start=1))
    body = {"model": name, "stream": False, "format": ANSWER, "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 20},
            "messages": [{"role": "system", "content": TASK},
                         {"role": "user", "content": f"Question: {question}\n\nSentences:\n{lines}\n\n"
                                                     "Number of the sentence that answers the question, or 0:"}]}
    if name.startswith("qwen3"):
        body["think"] = False
    reply = requests.post(URL, json=body, timeout=120)
    reply.raise_for_status()
    number = json.loads(reply.json()["message"]["content"])["number"]
    return number if isinstance(number, int) and 0 <= number <= len(places) else None


def ask(name):
    """One row for every question: what the ranking knows, what the model picked, and whether the first place is right."""
    from fmka.index import Index
    index, rows, chosen = Index(), [], (rules.MAX_QUOTES, meaning.SURE)
    for split in SETS:
        for q in load_questions(split)[0]:
            result = rules.quote(index, q["q"])
            rules.MAX_QUOTES, meaning.SURE = PLACES, float("inf")  # the ten best places, whatever the ranking thinks of them
            places = rules.quote(index, q["q"])["closest"]
            rules.MAX_QUOTES, meaning.SURE = chosen
            started = time.perf_counter()
            number = pick(name, q["q"], places)
            rows.append({"id": q["id"], "set": split, "answerable": not q.get("unanswerable"), "pick": number,
                         "seconds": round(time.perf_counter() - started, 2), "confidence": result["confidence"],
                         "action": bool(result["quotes"]) or result["confidence"] < meaning.SURE,
                         "first_right": not q.get("unanswerable") and is_right(places[0], q)})
            print(rows[-1], flush=True)
    return {"date": datetime.date.today().isoformat(), "commit": commit(), "model": name, "rows": rows}


def tally(rows, shown):
    """What the reader gets when the first place is shown as an answer for the rows that `shown` accepts."""
    of = lambda group: [r for r in rows if r["answerable"] and r["set"] in group]
    right = lambda group: sum(shown(r) and r["first_right"] for r in of(group))
    return {"first_right_everyday": right(EVERYDAY), "everyday": len(of(EVERYDAY)), "first_right_older": right(OLDER), "older": len(of(OLDER)),
            "first_right_share": round(float(np.mean([right(g) / len(of(g)) for g in (EVERYDAY, OLDER) if of(g)])), 4),
            "wrong_first": sum(shown(r) and r["answerable"] and not r["first_right"] for r in rows),
            "no_answer_shown": sum(shown(r) and not r["answerable"] for r in rows), "no_answer": sum(not r["answerable"] for r in rows)}


def compare(rows, limits):
    """limits: {set: limit of the ranking alone, chosen without this set}."""
    alone, agree = lambda r, limit: r["action"] and r["confidence"] >= limit, lambda r: r["pick"] == 1
    either = lambda r, limit: agree(r) or (r["pick"] != 0 and alone(r, limit))
    out = {"ranking alone": tally(rows, lambda r: alone(r, limits[r["set"]])),
           "the model picks the first place": tally(rows, agree),
           "the model picks the first place, or the ranking is sure and the model does not say none": tally(rows, lambda r: either(r, limits[r["set"]]))}
    second = {}  # a second limit where the model picks another place: the lowest that adds no wrong first quote on the other sets
    for s in SETS:
        others = [r for r in rows if r["set"] != s]
        most = tally(others, lambda r: alone(r, limits[s]))["wrong_first"]
        second[s] = next(float(v) for v in np.arange(0.8, 3.5, 0.02) if tally(others, lambda r: either(r, v))["wrong_first"] <= most)
    out["the same, with a limit of its own where the model picks another place"] = {
        **tally(rows, lambda r: either(r, second[r["set"]])), "limits": {s: round(v, 2) for s, v in second.items()}}
    return out


def main(argv):
    saved = ask(argv[1]) if argv[:1] == ["ask"] else json.loads(FILE.read_text(encoding="utf-8"))
    matching = json.loads((RESULTS / "matching.json").read_text(encoding="utf-8"))
    chosen = next(r for r in matching["sureness"] if r["aim"] == 0.2 and r["confidence"] == f"meaning + {meaning.LEAD:g} x lead over other documents")
    seconds = [r["seconds"] for r in saved["rows"]]
    saved["seconds"] = {"mean": round(float(np.mean(seconds)), 2), "over_8": sum(s > 8 for s in seconds), "questions": len(seconds)}
    saved["comparison"] = compare(saved["rows"], chosen["limits_without"])
    for name, row in saved["comparison"].items():
        print(f"{name}\n    {row}")
    write(saved, FILE)


if __name__ == "__main__":
    main(sys.argv[1:])
