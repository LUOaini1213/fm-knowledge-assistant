# Search, extraction and passage routing

This search ranks whole clauses. `POST /search` and `POST /ask` use it. The quoted answers compare every single sentence with the question instead ([quoted-answers.md](quoted-answers.md)); they use this search, with keywords only, when the search model cannot be loaded. Retrieval and requirement extraction were rerun on 2026-10-14 at the code of that date and reproduce the tables below exactly.

## Parsing and search

Parsing cuts numbered documents at clause numbers (for example "2.3.9", "CLAUSE 1.1", "4.2.1.2"), giving 2,180 chunks. Three safeguards keep the numbering clean:

- Contents pages are skipped.
- A new chapter must start at N.1, so a table value such as "12.5" inside chapter 3 is not read as a clause.
- Running headers and footers are removed.

Chunks hold tables and drawings as flattened text, so this search is weaker for an answer that stands only in a table cell. The quoted answers read tables separately, cell by cell or row by row.

Search is hybrid. BM25 keyword search is combined with dense vectors (bge-small) through reciprocal-rank fusion. The vectors are held in DuckDB with an HNSW index (the `vss` extension). Document restrictions apply before each candidate limit, so an allowed passage is not lost behind more highly ranked documents outside the filter. Omitted or empty `docs` means all documents; a nonempty filter with no matching documents returns no hits.

## Retrieval (40 answerable questions)

A hit means a chunk with the gold clause or page is ranked within the top k.

| Mode | Hit@1 | Hit@5 | MRR@20 |
|---|---|---|---|
| BM25 | 0.875 | 1.000 | 0.933 |
| Dense (bge-small, HNSW) | 0.825 | 1.000 | 0.894 |
| **Hybrid (RRF)** | **0.900** | **1.000** | **0.946** |

The hybrid search ranks a gold clause or page first for 36 of the 40 answerable questions (Hit@1 0.900, MRR@20 0.946).

## Requirement extraction

The extractor was scored on hand-labelled passages. A match needs the same comparator, value and unit, and matching is one-to-one.

| Split | Passages | Precision | Recall | F1 |
|---|---|---|---|---|
| Dev, first rules | 30 | 1.000 | 0.452 | 0.622 |
| Dev, after writing rules from its errors | 30 | 1.000 | 0.984 | 0.992 |
| **Test** (sampled and labelled only after the rules were fixed) | 20 | **0.943** | **0.717** | **0.815** |

Gold rows are keyed by the chunk id of a locally rebuilt index. `eval/eval_extraction.py` therefore refuses to score when a PDF in `data/raw` is not the tested edition from `sources.json`, when a gold chunk id is missing, or when the text behind a row no longer matches its `text_sha256` (`--pin-gold` writes those hashes; all 50 rows are pinned). The committed `extraction.json` was regenerated with this check on 2026-12-23, on the tested editions, with the same scores as before. Its `provenance` block records the commit and the index, gold and source fingerprints.

Recall on the test set is what to expect on new text. The misses are:

- one comparator shared by several values ("at least 900 mm wide, 480 mm deep");
- "from 900 mm to 1500 mm";
- sizes stated without a comparator word;
- symbols such as ">500mm".

## Passage routing

Stratified 5-fold cross-validation. The labels come from the documents' own structure, so no hand labelling was involved. Both feature families encode the same cleaned heading and body. Clause references are removed and no document-title or clause metadata is prepended. The pretrained sentence encoder is frozen; TF-IDF vocabulary and both classifiers are fitted separately within each training fold. `python -m fmka.classify` writes `eval/results/classification_corrected.json`.

The run on the existing 2,180-chunk local index produced the following results. The index fingerprint, cached model revision and actual package versions are recorded in [the run provenance](../eval/results/classification_corrected_provenance.json).

| Task | TF-IDF + LR acc / macro-F1 | Clean-content bge-small + LR acc / macro-F1 |
|---|---|---|
| Source document (8 classes) | 0.988 / 0.958 | 0.972 / 0.923 |
| Fire Code chapter (11 classes) | 0.852 / 0.771 | 0.804 / 0.773 |
| Accessibility chapter (9 classes) | 0.819 / 0.778 | 0.836 / 0.809 |

TF-IDF has the higher accuracy on source document and Fire Code chapter (Fire Code macro-F1 differs by 0.002); the embedding is ahead on both measures for the Accessibility chapter. These are within-corpus, chunk-level folds, not an evaluation on unseen documents; adjacent or similarly worded clauses can still make that task easier.

**Archived, with label leakage (not a valid comparison).** The earlier code reused retrieval vectors whose inputs included the document title and clause number; only the TF-IDF branch received cleaned text. [`classification.json`](../eval/results/classification.json) keeps that run for audit. F1 is macro-F1.

| Task | Passages | Classes | Majority | TF-IDF + LR | bge-small + LR (leaky) |
|---|---|---|---|---|---|
| Source document | 2,180 | 8 | acc 0.638 | acc 0.988 / F1 0.958 | acc 0.996 / F1 0.975 |
| Fire Code chapter | 1,390 | 11 | acc 0.187 | acc 0.852 / F1 0.771 | acc 0.895 / F1 0.864 |
| Accessibility Code chapter | 371 | 9 | acc 0.307 | acc 0.819 / F1 0.778 | acc 0.852 / F1 0.824 |

TF-IDF results are identical in both runs. Without the leaked metadata the embedding no longer has uniformly higher accuracy.
