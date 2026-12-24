"""Web page and HTTP API (FastAPI).

/           search page; /study is the page of the timing study
/quote      the default answer: the clause, quoted word for word; no language model
/clause     the whole clause around a quote; /pdf/... the local PDF
/ask        optional: an answer written by a language model, shown only if it passes the checks in answer.py
/search, /extract, /health, /corpora/...

Run: uvicorn fmka.api:app --port 8000   (after building the index with python -m fmka.cli build)
Without an index the page still works on a small fictional code.
"""
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, demo, study
from .answer import ask, llm_client
from .extract import extract, to_dicts
from .quote import quote, whole_clause
from .search import MODES, search

WEB = Path(__file__).parent / "web"
app = FastAPI(title="FM Knowledge Assistant", version=__version__,
              description="Finds and quotes clauses of Singapore building and facilities-management codes.")


# The JSON responses need no content at all. The two pages load their own script and stylesheet and nothing from
# outside. Swagger UI (/docs) and ReDoc load theirs from cdn.jsdelivr.net and run an inline bootstrap script, so they
# get a policy that allows that. A PDF gets no policy: the browser shows it in its own viewer.
_DOC_PAGES = ("/docs", "/redoc")
_PAGE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
             "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
_JSON_CSP = "default-src 'none'; frame-ancestors 'none'"
_DOCS_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
             "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
             "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https://fastapi.tiangolo.com; "
             "worker-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if response.headers.get("content-type") != "application/pdf":
        docs = request.url.path.startswith(_DOC_PAGES)
        response.headers.setdefault("Content-Security-Policy", _DOCS_CSP if docs else _JSON_CSP)
    return response


@lru_cache(maxsize=1)
def index():
    from .index import Index
    return Index()


_loading = Lock()


def corpus(name):
    """The official documents (built with `python -m fmka.cli build`) or the fictional code that comes with the tool."""
    if name == "demo":
        return demo.corpus()
    try:
        with _loading:
            return index()
    except Exception as exc:  # no database yet, or another process is rebuilding it
        raise HTTPException(503, "The official documents are not indexed on this computer. Run: python -m fmka.cli "
                                 "fetch, then python -m fmka.cli build. The fictional code works without them.") from exc


class SearchIn(BaseModel):
    query: str = Field(..., min_length=3, max_length=500)
    k: int = Field(5, ge=1, le=20)
    mode: str = "hybrid"
    docs: list[str] | None = None


class AskIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    docs: list[str] | None = None


class QuoteIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    corpus: Literal["official", "demo"] = "official"
    docs: list[str] | None = None


class TextIn(BaseModel):
    text: str = Field(..., min_length=3, max_length=20000)


def _ref(ix, chunk_id):
    r = ix.row(chunk_id)
    return {"chunk_id": int(chunk_id), "document": r["doc_id"], "title": ix.titles.get(r["doc_id"]),
            "clause": r["clause"] or None, "page": int(r["page"]), "heading": r["heading"]}


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@app.get("/", include_in_schema=False)
def search_page():
    return FileResponse(WEB / "index.html", headers={"Content-Security-Policy": _PAGE_CSP})


@app.get("/study", include_in_schema=False)
def study_page():
    return FileResponse(WEB / "study.html", headers={"Content-Security-Policy": _PAGE_CSP})


app.mount("/web", StaticFiles(directory=WEB), name="web")
app.include_router(study.router)


def _pdf(corpus_name, source):
    return (demo.FOLDER if corpus_name == "demo" else study.ROOT / "data" / "raw") / str(source.get("file"))


@app.get("/corpora/{name}")
def corpus_ep(name: Literal["official", "demo"]):
    """Which documents can be searched on this computer. Loads them, so that the first question has no extra wait."""
    try:
        found = corpus(name)
        quote(found, "a first question loads the word lists and the search model")
    except (HTTPException, RuntimeError) as exc:
        return {"ready": False, "problem": getattr(exc, "detail", str(exc)), "documents": []}
    return {"ready": True, "problem": None, "documents": [
        {"id": s["id"], "title": s["title"], "agency": s.get("agency"), "edition": s.get("edition"),
         "pdf": _pdf(name, s).is_file()} for s in found.sources.values()]}


@app.post("/quote")
def quote_ep(body: QuoteIn):
    try:
        result = quote(corpus(body.corpus), body.question, docs=body.docs)
    except RuntimeError as exc:  # an index from an older version
        raise HTTPException(503, str(exc)) from exc
    for q in result["quotes"] + result.get("closest", []):
        q["pdf"] = f"/pdf/{body.corpus}/{q['document']}#page={q['page']}"
    return result


@app.get("/clause")
def clause_ep(document: str, corpus_name: Literal["official", "demo"] = "official", clause: str | None = None,
              page: int | None = None, table: str | None = None):
    """The whole clause (or table, or page of a document without clause numbers) that a quote was taken from."""
    lines = whole_clause(corpus(corpus_name), document, clause, page, table)
    if not lines:
        raise HTTPException(404, "No such clause.")
    return lines


@app.get("/pdf/{corpus_name}/{document}", include_in_schema=False)
def pdf_ep(corpus_name: Literal["official", "demo"], document: str):
    """The local copy of a document. The page address (#page=35) is handled by the browser's PDF viewer."""
    source = corpus(corpus_name).sources.get(document)
    if source is None or not _pdf(corpus_name, source).is_file():
        raise HTTPException(404, "This PDF is not on this computer. Run: python -m fmka.cli fetch")
    return FileResponse(_pdf(corpus_name, source), media_type="application/pdf", content_disposition_type="inline",
                        filename=source["file"])


@app.post("/search")
def search_ep(body: SearchIn):
    if body.mode not in MODES:
        raise HTTPException(422, f"mode must be one of {MODES}")
    ix = index()
    return [{**_ref(ix, i), "score": s, "similarity": sim}
            for i, s, sim in search(ix, body.query, k=body.k, mode=body.mode, docs=body.docs)]


@app.post("/ask")
def ask_ep(body: AskIn):
    ix = index()
    a = ask(ix, body.question, client=llm_client(), docs=body.docs)
    message = None
    if a.status == "unverified":
        message = "The generated answer failed validation and has been withheld."
    elif a.status in ("not_found", "abstained_low_similarity"):
        message = a.text
    elif a.status == "extractive":
        message = "No language model configured; showing source passages."
    return {"status": a.status, "answer": a.text if a.status == "answered" else None,
            "message": message,
            "extracts": [{**_ref(ix, c), "text": ix.row(c)["text"]} for c in a.passages]
                        if a.status == "extractive" else [],
            "citations": [_ref(ix, c) for c in a.citations], "sources_considered": [_ref(ix, c) for c in a.passages],
            "problems": a.problems}


@app.post("/extract")
def extract_ep(body: TextIn):
    return to_dicts(extract(body.text))
