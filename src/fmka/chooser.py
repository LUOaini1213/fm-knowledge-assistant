"""Optional, off by default: a small language model on this computer checks which place answers the question.

    FMKA_CHOOSER=qwen3.5:4b uvicorn fmka.api:app      needs Ollama with this model on the same computer

The model gets the question and the ten best places of the ranking, and returns one number: a place, or 0 for "none of
them". It writes no text, so every quote stays word for word. The two have to agree: only when the model picks the place
that the ranking puts first is this place shown as the best match. Otherwise the page is unsure and shows the model's place
first. docs/match-by-meaning.md says what this gains and how long it takes.
"""
import json
import os

import requests

URL = os.environ.get("FMKA_CHOOSER_URL", "http://127.0.0.1:11434")
PLACES = 10
SECONDS = 60  # the first question also loads the model
TASK = ("You help an engineer to find the right sentence in building codes. You get a question and numbered sentences from the codes. "
        "Reply with the number of the sentence that directly answers the question, with the value or rule that was asked for, for the "
        "thing and the case that the question is about. If no sentence answers it, reply 0. Many questions have no answer in the list.")
ANSWER = {"type": "object", "properties": {"number": {"type": "integer"}}, "required": ["number"]}


def model():
    """The name of the model to ask; None when the switch is off."""
    return os.environ.get("FMKA_CHOOSER") or None


def as_line(number, statement):
    """One place in few words: the last title above it, the end of its lead-in and the start of the sentence."""
    title = statement["heading"].split(" > ")[-1].partition(" ")[2][:70]
    lead = " / ".join(words for _, words in statement["lead"])[-110:]
    return f"[{number}] ({title}) {lead + ': ' if lead else ''}{statement['text'][:240]}"


def pick(name, question, statements):
    """The number of the statement that the model picks, counted from 1; 0 for none of them; None when it cannot be asked."""
    lines = "\n".join(as_line(n, s) for n, s in enumerate(statements, start=1))
    body = {"model": name, "stream": False, "format": ANSWER, "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 20},
            "messages": [{"role": "system", "content": TASK},
                         {"role": "user", "content": f"Question: {question}\n\nSentences:\n{lines}\n\n"
                                                     "Number of the sentence that answers the question, or 0:"}]}
    if name.startswith("qwen3"):
        body["think"] = False  # it would first write a long text that nobody reads
    try:
        reply = requests.post(f"{URL}/api/chat", json=body, timeout=SECONDS)
        reply.raise_for_status()
        number = json.loads(reply.json()["message"]["content"])["number"]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None
    return number if isinstance(number, int) and 0 <= number <= len(statements) else None
