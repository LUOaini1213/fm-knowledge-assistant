"""The two pages and the routes they use: everything local, the fictional code always available, English and Chinese."""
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


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node, which GitHub's runners have")
@pytest.mark.parametrize("script", ["common.js", "app.js", "study.js"])
def test_the_page_scripts_have_no_syntax_error(script):
    checked = subprocess.run(["node", "--check", str(WEB / script)], capture_output=True, text=True, timeout=60)
    assert checked.returncode == 0, checked.stderr


@pytest.mark.parametrize("script", ["app.js", "study.js"])
def test_every_text_exists_in_english_and_chinese(script):
    source = (WEB / script).read_text(encoding="utf-8")
    english, chinese = source.split("\n  zh: {")[0], source.split("\n  zh: {")[1].split("\n};")[0]
    keys = [re.findall(r"^    (\w+):", part, re.M) for part in (english, chinese)]
    assert keys[0] == keys[1] and len(keys[0]) > 20
    values = [re.findall(r"\{\w+\}", part) for part in (english, chinese)]
    assert sorted(values[0]) == sorted(values[1])  # the same names to fill in
    used = set(re.findall(r"""\bt\("(\w+)\"""", source)) | set(re.findall(r'data-t="(\w+)"', (WEB / "index.html").read_text(encoding="utf-8")))
    assert used <= set(keys[0]) | {"title", "label", "find", "closest"}


def test_the_fictional_code_works_without_the_official_documents(client):
    assert client.get("/corpora/official").json()["ready"] is False
    fictional = client.get("/corpora/demo").json()
    assert fictional["ready"] and fictional["documents"][0]["pdf"] is True
    answer = client.post("/quote", json={"question": "How wide must the entrance door be?", "corpus": "demo"}).json()
    assert answer["status"] == "found" and answer["quotes"][0]["clause_ref"] == "2.2.1"
    assert answer["quotes"][0]["pdf"] == "/pdf/demo/fictional_site_code#page=3"
    assert client.post("/quote", json={"question": "How wide must the entrance door be?"}).status_code == 503


def test_not_found_still_links_the_closest_clauses(client):
    answer = client.post("/quote", json={"question": "How many parking spaces does an office need?", "corpus": "demo"}).json()
    assert answer["quotes"] == [] and all(q["pdf"].startswith("/pdf/demo/") for q in answer["closest"])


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
