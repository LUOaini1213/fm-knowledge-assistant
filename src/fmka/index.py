"""Build and load the knowledge index: chunks and statements, a vector for each of them, and an in-memory BM25.

The vectors of the chunks have an HNSW index in the database (search.py). The vectors of the statements are read into
memory and compared one by one with the question (meaning.py), which takes some milliseconds.

Nothing built here is committed: the chunk text and vectors are derived from documents whose terms do not allow
redistribution, so each user rebuilds them locally from the official URLs in sources.json (python -m fmka.cli build).
"""
import json
import os
import tempfile
from functools import cached_property
from pathlib import Path

import duckdb
import pandas as pd

from .meaning import pack, statement_text, unpack
from .parse import parse_all
from .retrieval import BM25, VectorStore
from .statements import COLUMNS, all_statements

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "data" / "processed" / "fmka.duckdb"
MODEL = "BAAI/bge-small-en-v1.5"
DIM = 384
PROGRESS = 2000  # sentences between two lines of progress
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # bge retrieval instruction


def embedder():
    from sentence_transformers import SentenceTransformer
    try:
        return SentenceTransformer(MODEL, local_files_only=True)  # no network access once the model is on this computer
    except OSError:
        return SentenceTransformer(MODEL)


def passage_text(row, titles):
    """What gets embedded: document title and clause heading give context the clause body often lacks."""
    head = f"{titles.get(row['doc_id'], row['doc_id'])}. Clause {row['clause']} {row['heading']}".strip()
    return f"{head}. {row['text']}"


def build(sources=ROOT / "sources.json", raw=ROOT / "data" / "raw", db=DB, model=None):
    db, say = Path(db), lambda text: print(text, flush=True)  # it takes minutes, so say what is going on
    say("Reading the PDFs (1 to 2 minutes) ...")
    chunks = pd.DataFrame(parse_all(sources, raw))
    chunks.insert(0, "chunk_id", range(len(chunks)))
    titles = {s["id"]: s["title"] for s in json.loads(Path(sources).read_text(encoding="utf-8"))}
    statements = pd.DataFrame(all_statements(sources, raw), columns=COLUMNS)
    say("Loading the search model ...")
    model = model or embedder()
    encode = lambda texts: model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    say(f"Working out the meaning of {len(chunks):,} passages ...")
    vecs = encode([passage_text(r, titles) for r in chunks.to_dict("records")])
    texts = [statement_text({**s, "lead": json.loads(s["lead"])}, titles.get(s["doc_id"], s["doc_id"])) for s in statements.to_dict("records")]
    vectors = []
    for at in range(0, len(texts), PROGRESS):
        say(f"Working out the meaning of sentence {at + 1:,} to {min(at + PROGRESS, len(texts)):,} of {len(texts):,} ...")
        vectors += pack(encode(texts[at:at + PROGRESS]))
    statement_vectors = pd.DataFrame({"position": range(len(texts)), "v": vectors})
    db.parent.mkdir(parents=True, exist_ok=True)
    # Build beside the destination, then publish only the fully closed database.
    # An extension/vector/write failure must leave the previous index usable.
    with tempfile.TemporaryDirectory(prefix=f".{db.name}.build-", dir=db.parent) as tmp:
        staged = Path(tmp) / db.name
        con = duckdb.connect(str(staged))
        try:
            # executemany otherwise commits every row, making first-start builds
            # unnecessarily slow on container filesystems.
            con.execute("BEGIN TRANSACTION")
            con.execute("create table chunks as select * from chunks")
            con.execute("create table statements as select * from statements")
            con.execute("create table statement_vectors as select position::INTEGER as position, v::BLOB as v from statement_vectors")
            con.execute("create table sources as select * from read_json_auto(?)", [str(sources)])
            VectorStore(con, DIM).build(chunks.chunk_id, vecs)
            con.execute("COMMIT")
            con.execute("CHECKPOINT")
        finally:
            con.close()
        os.replace(staged, db)
    say(f"Index ready: {len(texts):,} sentences, list items and table rows. Start the page with: uvicorn fmka.api:app --port 8000")
    return len(chunks)


class Corpus:
    """Chunks, statements and sources in memory: what keyword search and quoted answers need."""

    search_mode = "bm25"
    statement_vectors = None

    def __init__(self, chunks, sources, statements=None):
        self.chunks = chunks
        self.sources = {s["id"]: s for s in sources}
        self.titles = {s["id"]: s["title"] for s in sources}
        self.bm25 = BM25([f"{h} {t}" for h, t in zip(chunks.heading, chunks.text)])
        self._statements = statements

    def statements(self):
        return self._statements

    @cached_property
    def statement_index(self):
        from .quote import StatementIndex
        rows = [{**s, "lead": json.loads(s["lead"]), "page": int(s["page"])} for s in self.statements()]
        return StatementIndex(rows, self.titles)

    def row(self, chunk_id):
        return self.chunks.iloc[int(chunk_id)].to_dict()

    @classmethod
    def from_pdfs(cls, sources_path, raw_dir):
        """A small corpus read straight from its PDFs, without vectors and without a database."""
        sources = json.loads(Path(sources_path).read_text(encoding="utf-8"))
        return cls(pd.DataFrame(parse_all(sources_path, raw_dir)), sources, all_statements(sources_path, raw_dir))


OLD_INDEX = "This index was built by an older version. Run: python -m fmka.cli build"
NO_INDEX = ("The official documents are not indexed on this computer. Run: python -m fmka.cli fetch, then python -m fmka.cli "
            "build. The fictional code works without them.")


class Index(Corpus):
    """Read-side handle on the built database, used by search, answer, quote and the API."""

    def __init__(self, db=DB, model=None):
        self.con = duckdb.connect(str(db), read_only=True)
        self.store = VectorStore(self.con, DIM)
        super().__init__(self.con.execute("select * from chunks order by chunk_id").df(),
                         self.con.execute("select * from sources").df().to_dict("records"))
        self._model = model

    def statements(self):
        with self.con.cursor() as cursor:
            columns = cursor.execute("select column_name from duckdb_columns() where table_name = 'statements'").fetchall()
            if {name for name, in columns} != set(COLUMNS):
                raise RuntimeError(OLD_INDEX)
            return cursor.execute("select * from statements order by rowid").df().to_dict("records")

    @cached_property
    def statement_vectors(self):
        """One row for every statement, in the same order."""
        with self.con.cursor() as cursor:
            if not cursor.execute("select 1 from duckdb_tables() where table_name = 'statement_vectors'").fetchall():
                raise RuntimeError(OLD_INDEX)
            return unpack([v for v, in cursor.execute("select v from statement_vectors order by position").fetchall()])

    @property
    def model(self):
        if self._model is None:
            self._model = embedder()
        return self._model

    @cached_property
    def search_mode(self):
        """Hybrid search, or keywords only when the embedding model is not on this computer and cannot be fetched."""
        try:
            return "hybrid" if self.model else "bm25"
        except (ImportError, OSError):
            return "bm25"

    def embed_query(self, q):
        return self.model.encode([QUERY_PREFIX + q], normalize_embeddings=True)[0]
