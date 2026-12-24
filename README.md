# FM Knowledge Assistant

Ask a question about a Singapore building or facilities-management code. The tool shows the clause that answers it, word for word, with the clause number and a link that opens the PDF at the right page. No language model writes the answer, and your question does not leave your computer.

![The search page: a question, the quoted sentence with the value marked, the clause number with a copy button, and a link to the PDF page](docs/search-page.png)

*The picture shows a small fictional code that comes with the project. It is not a real requirement.*

**What it does.** You ask "How wide must an exit door be?". You get the sentence of the clause that holds the answer, with the value marked. When it is not clear-cut, up to three clauses are shown to compare. When nothing fits, the tool says "Not found in these documents". Words of your question that the quote does not contain are named, so that a wrong match is easy to spot.

**What was measured.** 24 test questions were kept apart while the rules were fixed, and then scored once ([how, and with which limits](docs/quoted-answers.md)):

| Test questions | Count | 95% interval |
|---|---|---|
| The first quote has the right value and the right clause | 11 of 20 | 32% to 77% |
| Right value and right clause among the first three quotes | 11 of 20 | 32% to 77% |
| The first quote is wrong | 5 of 20 | 9% to 49% |
| Nothing shown, although the documents have the answer | 4 of 20 | 6% to 44% |
| The documents have no answer, and the tool says so | 3 of 4 | 19% to 99% |

So the first quote answered only about half of the test questions. It came from the right clause for 14 of the 20 questions. Use the tool to find the place, and read the clause before you use a value.

All 151 quotes that the tool gave for the development, tuning and test questions stand word for word on the PDF page that their link opens (or start there and run on to the next page).

**What is not known.**

- **Does it save time?** A small timing study with five people is prepared: ten questions, five with the PDFs alone and five with the tool ([guide for the person who runs it](docs/study-guide.md), [中文](docs/study-guide.zh.md)). **Not run yet.**
- **How well does it do on your questions?** All questions above were written for this project, not collected from engineers at work.
- **Does the clause apply to your building?** The tool does not decide that. Conditions and exceptions in the clause still apply, and they can stand in another clause.

## Try it on the fictional code

This needs no official documents and no search model. Python 3.11, from the repository root:

```bash
pip install -r requirements-ci.txt
pip install -e . --no-deps
python -m fmka.cli quote --demo "How wide must the entrance door be?"
uvicorn fmka.api:app --port 8000        # then open http://localhost:8000
```

The page has one search box. `Enter` searches, `/` goes back to the box, and the button at the top right changes the interface to Chinese. Clauses stay in English, as published. The page loads nothing from the internet and answers only on your own computer.

## Use it with the official documents

```bash
pip install -r requirements.txt         # adds the search model's packages
python -m fmka.cli fetch                # official PDFs into data/raw, for local use only
python -m fmka.cli build                # reads and indexes them into data/processed/fmka.duckdb
uvicorn fmka.api:app --port 8000
```

`fetch` and the first `build` need an internet connection: the first for the PDFs, the second for the search model (bge-small, which runs on the processor). After that the page works offline. If the model cannot be loaded, search uses keywords only, and the page says so.

Stop the page before you run `build` again, and start it afterwards: on Windows an index that is in use cannot be replaced. If a build fails, the old index stays as it was.

With Docker: `docker build -t fmka . && docker run -p 127.0.0.1:8000:8000 fmka`. The image fetches and indexes the documents on first start, and stops if either step fails.

Eight official documents, all publicly downloadable:

| id | Document | Agency |
|---|---|---|
| firecode2023 | Code of Practice for Fire Precautions in Buildings 2023 | SCDF |
| accessibility2025 | Code on Accessibility in the Built Environment 2025 v1.1 | BCA |
| copeh2024 | Code of Practice on Environmental Health (2024) | NEA |
| lift_obc2024 | Guide on Specifications for Outcome-Based Lift Maintenance Contracts (2024) | BCA |
| psi_owner2024, psi_engineer2024 | Periodic Structural Inspection of Existing Buildings: owner's guide and engineers' guidelines (2024) | BCA |
| gm_maintainability_eb | Green Mark 2021 Maintainability (Existing Buildings) Technical Guide v2.1 | BCA |
| gm_energy | Green Mark 2021 Energy Efficiency Technical Guide R2.1 | BCA |

**Licensing.** SCDF's and BCA's terms of use do not allow the contents to be republished, so this repository contains no document text, chunks or vectors. `sources.json` lists the official addresses and the SHA-256 of the tested editions. PUB's codes were left out because PUB's terms forbid storing its material in an information retrieval system. The evaluation questions are written in the project's own words and point to clause numbers. The fictional code ([text](src/fmka/demo_code/code.txt)) was written for this project; its numbers are invented.

## The timing study

`/study` runs the study on one computer: a participant code instead of a name, a four-minute limit per question, a "give up" button, and an order that is fixed in advance for every code. Every answer is written to a local file at once (`data/study`, which git ignores), and a session can be continued after a break. `python eval/analyse_study.py` then reports time, right and wrong answers, give-ups, the difference for each person and an exact permutation test. With five people the smallest possible p-value is 0.0625, so the study can give a first impression, not a proof. The ten questions go into [`study/questions.json`](study/README.md).

## More

- [Quoted answers](docs/quoted-answers.md): how the sentence is chosen, how the rules were fixed, all results, limits.
- [Search, extraction and passage routing](docs/search-and-extraction.md): the hybrid search ranks a right clause or page first for 36 of 40 questions, and a separate extractor of requirements ("not less than 850 mm") scores F1 0.815 on a 20-passage test set.
- [Answers written by a language model](docs/generated-answers.md): the older, optional path (`POST /ask`). Its guard withheld every draft: 0 of 40 answerable questions got a shown answer. That is why the quoted clause is now the default.

| Address | What it gives |
|---|---|
| `GET /` and `GET /study` | the two pages |
| `POST /quote` | the quoted clauses as JSON |
| `GET /clause`, `GET /pdf/...` | the whole clause; the local PDF |
| `POST /search`, `POST /extract` | search hits; quantitative requirements in a text |
| `POST /ask` | optional: an answer by a language model that passed the checks |

## Tests

```bash
python -m pytest -q tests                # no model and no official document needed
python eval/check_readme.py              # every number in this page and in docs/ against the result files
python eval/eval_claim_guard.py --check  # the checks of the optional language-model path
python tests/mutate.py                   # plants bugs one by one; every one must fail a test
```

`tests/mutate.py` changes source files for a moment and restores them. Run it alone, with no editor, test, build or application using the checkout. With the official documents in place, `python eval/eval_quotes.py --split dev` measures the quotes again.

## Limits

- Eight documents, in the editions that `sources.json` names. A newer edition needs a new `fetch`, and `eval/` must be run again.
- The words of the question must meet the words of the code. A question in very different words can end in "not found" or in a wrong quote.
- A question with two parts often gets a quote for one part only. Ask the parts one by one.
- Drawings are not read. Tables are quoted row by row as printed.
- The question sets are small and were written for this project.
