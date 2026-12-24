"""The optional chooser: it returns a number and nothing else, and the quotes stay word for word."""
import json

import pytest
import requests

from fmka import chooser
from fmka.quote import as_text, quote
from test_meaning import FAR, library

DOORS = library(("a", "1.1", "A door shall have a width of 850 mm."), ("a", "2.1", "A door in a pool room shall have a width of 950 mm."),
                ("a", "3.1", "A ramp shall be dry."), FAR)


@pytest.fixture
def answers(monkeypatch):
    """Sets what the model replies; returns the requests that it got."""
    sent = []

    def reply_with(content, status=200):
        class Reply:
            def raise_for_status(self):
                if status != 200:
                    raise requests.HTTPError(status)

            def json(self):
                return {"message": {"content": content}}
        monkeypatch.setenv("FMKA_CHOOSER", "qwen3.5:4b")
        monkeypatch.setattr(requests, "post", lambda url, json, timeout: sent.append((url, json)) or Reply())
        return sent
    return reply_with


def test_off_by_default_no_model_is_asked(monkeypatch):
    monkeypatch.delenv("FMKA_CHOOSER", raising=False)
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("a model was asked"))
    assert quote(DOORS, "How wide must a door be?")["chooser"] is None


def test_when_both_agree_the_first_place_is_the_best_match(answers):
    sent = answers('{"number": 1}')
    result = quote(DOORS, "How wide must a door be?")
    assert result["status"] == "found" and [q["clause"] for q in result["quotes"]] == ["1.1"] and result["chooser"] == "qwen3.5:4b"
    url, body = sent[0]
    assert url.startswith("http://127.0.0.1:") and body["think"] is False and body["options"]["temperature"] == 0
    assert "[1] () A door shall have a width of 850 mm." in body["messages"][1]["content"] and "[4]" in body["messages"][1]["content"]
    assert "qwen3.5:4b" in as_text(result)


def test_when_the_model_picks_another_place_the_page_is_unsure_and_shows_that_place_first(answers):
    answers('{"number": 3}')
    result = quote(DOORS, "How wide must a door be?")
    assert result["status"] == "unsure" and [q["clause"] for q in result["closest"]] == ["3.1", "1.1", "2.1"]


def test_none_of_them_makes_it_unsure(answers):
    answers('{"number": 0}')
    result = quote(DOORS, "How wide must a door be?")
    assert result["status"] == "unsure" and [q["clause"] for q in result["closest"]] == ["1.1", "2.1", "3.1"] and result["chooser"]


@pytest.mark.parametrize("content, status", [("a door of 1000 mm", 200), ('{"number": 99}', 200), ('{"number": "1"}', 200), ("[]", 200),
                                             ('{"number": 1}', 500)])
def test_without_a_usable_number_the_ranking_decides_alone(answers, monkeypatch, content, status):
    monkeypatch.delenv("FMKA_CHOOSER", raising=False)
    alone = quote(DOORS, "How wide must a door be?")
    answers(content, status)
    assert json.dumps(quote(DOORS, "How wide must a door be?")) == json.dumps(alone) and alone["chooser"] is None


def test_a_line_for_the_model_is_short():
    statement = {"heading": "1 Doors > 1.2 Exit doors", "lead": [["a.", "Every exit door " * 30]], "text": "shall open outwards. " * 40}
    line = chooser.as_line(7, statement)
    assert line.startswith("[7] (Exit doors) ") and len(line) < 460
