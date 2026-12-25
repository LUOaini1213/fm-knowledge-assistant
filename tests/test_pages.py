"""The two pages and the routes they use: everything local, the fictional code always available, English and Chinese."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fmka import api, demo, study

WEB = Path(api.__file__).parent / "web"
PAGE_POLICY = "default-src 'none'; script-src 'self'; style-src 'self';"


@pytest.fixture
def client(monkeypatch):
    """A computer without the official documents."""
    def missing():
        raise OSError("no database")
    monkeypatch.setattr(api, "index", missing)
    return TestClient(api.app)


@pytest.mark.parametrize("path", ["/", "/study"])
def test_pages_load_nothing_from_outside(client, path):
    page = client.get(path)
    assert page.status_code == 200 and page.headers["content-security-policy"].startswith(PAGE_POLICY)
    files = re.findall(r'(?:src|href)="([^"]+)"', page.text)
    assert files and all(f.startswith("/web/") or f == "data:," for f in files)
    assert all(client.get(f).status_code == 200 for f in files if f.startswith("/web/"))
    assert "<script>" not in page.text and " style=" not in page.text  # the policy would block both


def test_no_address_outside_this_computer_in_any_page_file():
    for file in WEB.iterdir():
        assert not re.search(r"https?://|//[a-z]+\.", file.read_text(encoding="utf-8").replace("// ", "")), file.name


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="needs node, which GitHub's runners have")


@needs_node
@pytest.mark.parametrize("script", ["common.js", "app.js", "study.js"])
def test_the_page_scripts_have_no_syntax_error(script):
    checked = subprocess.run(["node", "--check", str(WEB / script)], capture_output=True, text=True, timeout=60)
    assert checked.returncode == 0, checked.stderr


# ---------- what the pages do, on the small stand-in for the browser in pages.js ----------
def shown(scenario):
    run = subprocess.run(["node", str(Path(__file__).with_name("pages.js")), scenario], capture_output=True, encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


@needs_node
def test_a_late_answer_never_stands_under_another_question():
    page = shown("answers_in_the_wrong_order")
    assert page["asked"] == "Question: second" and "answer to <second>" in page["quotes"] and "first" not in page["quotes"]


@needs_node
def test_an_answer_from_the_other_documents_is_thrown_away():
    page = shown("documents_changed_while_searching")
    assert "fictional code" in page["banner"] and page["quotes"] == "" and page["status"] == ""


@needs_node
def test_the_page_names_what_the_quote_does_not_have():
    quotes = shown("answers_in_the_wrong_order")["quotes"]
    for text in ("not in this quote: a time or a length", "not in this quote: roof", "not in the quoted sentence: rail"):
        assert text in quotes


@needs_node
def test_without_a_clear_match_the_page_shows_sentences_but_not_as_an_answer():
    page = shown("no_clear_match")
    assert page["status"].startswith("Not sure. These are the closest sentences") and page["quotes"] == ""
    assert page["closestHidden"] is False and "closest to <first>" in page["closest"] and "Not found" not in page["status"]


@needs_node
def test_a_guide_without_clause_numbers_is_cited_by_section_or_question_and_page():
    page = shown("a_guide_without_clause_numbers")
    assert page["status"] == "3 places may fit. Compare them."
    for place in ("Section 3.3.3, PDF page 7", "Q5, PDF page 7", "PDF page 7 (no clause number)"):
        assert place in page["quotes"]
    assert page["buttons"] == ["Copy 3.3.3, PDF page 7", "Copy Q5, PDF page 7", "Copy PDF page 7"]
    assert page["quotes"].count("The sentence uses other words than your question") == 3


@needs_node
def test_after_a_search_the_key_c_opens_and_closes_the_clause_around_the_first_sentence():
    assert shown("keys") == {"focused": True, "states": [False, True, False, False]}


@needs_node
def test_the_window_moves_to_the_quoted_sentence_after_the_clause_has_been_loaded():
    """The text of the clause arrives later than the key. Before, the sentence stood below the edge of the window."""
    page = shown("the_whole_clause")
    assert page["before"] == [] and page["after"] == [["answer to <first> from official", "center"]] and page["again"] == page["after"] * 2


@needs_node
def test_advice_is_marked_and_the_requirement_stands_beside_it():
    quotes = shown("advice_and_neighbours")["quotes"]
    assert "Advice in the code, not a requirement." in quotes and "The clause itself requires: (b) 900 mm." in quotes
    assert "The same item also says: An accessway 1:15." in quotes
    assert "Height (m): up to 10" in quotes and "›" not in quotes, "the sign between two levels of a header is not printed in the document"


@needs_node
def test_the_tool_opened_from_the_study_cannot_be_switched_to_the_fictional_code():
    assert "Try the fictional code" not in shown("opened_from_the_study")["banner"]
    assert "Try the fictional code" in shown("no_clear_match")["banner"]


@needs_node
def test_the_study_page_says_that_it_is_loading_and_what_happened_to_the_last_question():
    assert "can take several minutes" in shown("loading")["step"]
    late = shown("time_is_up")
    assert late["step"].startswith("Time is up.") and late["title"].startswith("Time is up.")
    second = shown("second_half")["step"]
    assert second.startswith("Answer saved.") and "close all other tabs" in second
    assert "Nothing was counted" in shown("trial_done")["step"]


@needs_node
def test_the_time_left_stands_in_the_tab_title_and_the_question_closes_itself():
    page = shown("the_clock_runs_out")
    assert page["running"].startswith("0:30") and page["sent"]["outcome"] == "timed_out" and page["step"].startswith("Time is up.")


@needs_node
def test_a_draft_belongs_to_one_person_and_the_tool_opens_in_one_tab():
    page = shown("question_page")
    assert (page["other"], page["own"], page["draft_after"]) == ("", "999 weeks", None) and page["sent"]["value"] == "999 weeks"
    assert page["tool"] == "/?corpus=official&lang=en&study=1"


@pytest.mark.parametrize("script", ["app.js", "study.js"])
def test_every_text_exists_in_english_and_chinese(script):
    source = (WEB / script).read_text(encoding="utf-8")
    english, chinese = source.split("\n  zh: {")[0], source.split("\n  zh: {")[1].split("\n};")[0]
    keys = [re.findall(r"^    (\w+):", part, re.M) for part in (english, chinese)]
    assert keys[0] == keys[1] and len(keys[0]) > 20
    values = [re.findall(r"\{\w+\}", part) for part in (english, chinese)]
    assert sorted(values[0]) == sorted(values[1])  # the same names to fill in
    page = (WEB / {"app.js": "index.html", "study.js": "study.html"}[script]).read_text(encoding="utf-8")
    used = set(re.findall(r"""\bt\("(\w+)\"""", source)) | set(re.findall(r'data-t="(\w+)"', page))
    assert used <= set(keys[0])
    if script == "app.js":
        from fmka.quote import KINDS
        assert set(KINDS) <= set(keys[0]) and {"found", "candidates", "unsure", "not_found", "not_english"} <= set(keys[0])


def test_the_fictional_code_works_without_the_official_documents(client):
    assert client.get("/corpora/official").json()["ready"] is False
    fictional = client.get("/corpora/demo").json()
    assert fictional["ready"] and fictional["documents"][0]["pdf"] is True
    answer = client.post("/quote", json={"question": "How wide must the entrance door be?", "corpus": "demo"}).json()
    assert answer["status"] == "found" and answer["quotes"][0]["clause_ref"] == "2.2.1"
    assert answer["quotes"][0]["pdf"] == "/pdf/demo/fictional_site_code#page=3"
    assert client.post("/quote", json={"question": "How wide must the entrance door be?"}).status_code == 503


def test_the_closest_clauses_have_links_too(client):
    answer = client.post("/quote", json={"question": "How many parking spaces does an office need?", "corpus": "demo"}).json()
    assert answer["quotes"] == [] and answer["closest"] and all(q["pdf"].startswith("/pdf/demo/") for q in answer["closest"])


def test_every_route_says_what_to_do_when_there_is_no_index(client):
    for path, body in (("/quote", {"question": "How wide must a door be?"}), ("/search", {"query": "door width"}),
                       ("/ask", {"question": "How wide must a door be?"})):
        answer = client.post(path, json=body)
        assert answer.status_code == 503 and "fmka.cli build" in answer.json()["detail"], path


def test_the_whole_clause_can_be_read(client):
    where = {"corpus_name": "demo", "document": "fictional_site_code", "clause": "2.2.1"}
    assert [line["text"] for line in client.get("/clause", params=where).json()][-1].startswith("Exception:")
    assert client.get("/clause", params={**where, "clause": "9.9"}).status_code == 404


def test_the_pdf_opens_in_the_browser_and_only_known_documents_are_served(client):
    pdf = client.get("/pdf/demo/fictional_site_code")
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content == demo.PDF.read_bytes()
    assert pdf.headers["content-disposition"].startswith("inline")
    assert "content-security-policy" not in pdf.headers and pdf.headers["x-content-type-options"] == "nosniff"
    for name in ("sources", "..%2F..%2Fsources.json", "site_offices.pdf"):
        assert client.get(f"/pdf/demo/{name}").status_code == 404


def test_an_index_of_an_older_version_is_reported_not_a_crash(monkeypatch):
    class Old:
        def __getattr__(self, name):
            raise RuntimeError("This index was built by an older version. Run: python -m fmka.cli build")
    monkeypatch.setattr(api, "index", Old)
    client = TestClient(api.app)
    assert "older version" in client.get("/corpora/official").json()["problem"]
    answer = client.post("/quote", json={"question": "How wide must a door be?"})
    assert answer.status_code == 503 and "fmka.cli build" in answer.json()["detail"]


def test_the_study_page_says_what_is_missing(client, monkeypatch, tmp_path):
    monkeypatch.setattr(study, "QUESTIONS", tmp_path / "questions.json")
    setup = client.get("/study/api/setup").json()
    assert setup["ready"] is False and "questions.json is missing" in setup["problems"][0]
