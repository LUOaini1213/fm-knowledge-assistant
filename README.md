# FM Knowledge Assistant

Ask a question about a Singapore building or facilities-management code. The tool shows the sentence of the clause that answers it, word for word, with the clause number and a link that opens the PDF at the right page. It covers eight official documents, among them the Fire Code 2023 (SCDF), the Accessibility Code 2025 (BCA) and the Environmental Health Code 2024 (NEA). No language model writes the answer, and your question does not leave your computer.

中文：输入一个关于新加坡建筑规范的问题（用英文），工具给出规范原文、条文编号，并在对应页打开 PDF。在 [FINAL RESULT MISSING] 道有答案的新问题里，工具有把握并且答对 [FINAL RESULT MISSING] 道；有 [FINAL RESULT MISSING] 道，正确的原文出现在页面上。使用数值前请先读条文。是否省时间还没有测过。

![The search page: a question, the quoted sentence with the value marked, the clause number with a copy button, and a link to the PDF page](docs/search-page.png)

*The picture shows a small fictional code that comes with the project. It is not a real requirement.*

**What it does.** You ask in your own words, for example "How far must a cooling tower be from the neighbour's windows?". The tool compares the meaning of your question with every sentence, list item and table row of the documents. The best match is quoted, with the value marked. When several places fit equally well, up to three are shown to compare. When the tool is not sure, it says so and shows the three closest sentences, marked as unsure. One click, or the key `c`, opens the whole clause around a sentence.

**What was measured.** **[FINAL RESULT MISSING] new questions** were kept apart until the program was finished; [FINAL RESULT MISSING] have an answer in the documents and [FINAL RESULT MISSING] do not. An AI assistant wrote them in everyday words and checked the answers against the PDFs. No engineer has checked them. The set was scored once, on [FINAL RESULT MISSING], with the code of commit `[FINAL RESULT MISSING]` ([how, and with which limits](docs/quoted-answers.md)):

| Final questions | Result (95% interval) |
|---|---|
| The tool is sure, and its first quote has the right value and the right clause | [FINAL RESULT MISSING] |
| The tool is sure, but its first quote is wrong | [FINAL RESULT MISSING] |
| Of the answers shown as "best match", this many are right | [FINAL RESULT MISSING] |
| The first sentence on the page is right, whether the tool is sure or not | [FINAL RESULT MISSING] |
| The first sentence on the page is in the right clause | [FINAL RESULT MISSING] |
| The right sentence is on the page, among up to three | [FINAL RESULT MISSING] |
| The documents have no answer, and the tool gives none | [FINAL RESULT MISSING] |

For [FINAL RESULT MISSING] of the [FINAL RESULT MISSING] questions the tool was sure and right; for [FINAL RESULT MISSING] of the [FINAL RESULT MISSING] the right sentence stands on the page. The first version was right for 6 of 28 such questions ([history](docs/quotes-by-words.md)). Use the tool to find the place, and read the clause before you use a value.

All 459 passages that the tool showed for the 237 development questions stand word for word on the PDF page that their link opens (or start there and run on to the next page).

**What is not known.**

- **Does it save time?** A small timing study with four or six people is planned: ten questions each, five with the PDFs alone and five with the tool ([guide for the person who runs it](docs/study-guide.md), [中文](docs/study-guide.zh.md)). The pages, the [questions](study/README.md) and the analysis are ready. **Not run yet.**
- **How well does it do on your questions?** All questions above were written for this project, not collected from engineers at work. No engineer has checked them.
- **Does the clause apply to your building?** The tool does not decide that. Conditions and exceptions in the clause still apply, and they can stand in another clause.

## Try it on the fictional code

This needs no official documents and no search model. Python 3.11, from the repository root:

```bash
pip install -r requirements-ci.txt
pip install -e . --no-deps
python -m fmka.cli quote --demo "How wide must the entrance door be?"
uvicorn fmka.api:app --port 8000        # then open http://localhost:8000
```

If another program uses port 8000, take another number, for example 8001. The page has one search box. `Enter` searches, `/` goes back to the box, and the button at the top right changes the interface to Chinese. Clauses stay in English, as published. The page loads nothing from the internet and answers only on your own computer.

## Use it with the official documents

```bash
pip install -r requirements.txt         # adds the search model's packages
python -m fmka.cli fetch                # official PDFs into data/raw, for local use only
python -m fmka.cli build                # reads and indexes them into data/processed/fmka.duckdb
uvicorn fmka.api:app --port 8000
```

`fetch` and the first `build` need an internet connection: the first for the PDFs, the second for the search model (bge-small, which runs on the processor). After that the page works offline. `build` took 12 minutes on the processor of a laptop with other programs running, 10 of them for the vectors of 16,522 sentences, list items and table rows; the index is 25 MB. A graphics card makes it faster. If the model cannot be loaded, search uses keywords only, and the page says so. It then finds far less for questions in everyday words.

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

The study has not been run, and there are no results. `/study` runs it on one computer: a participant code instead of a name, a four-minute limit per question, a "give up" button, and an order that is fixed in advance for every code. Every answer is written to a local file at once (`data/study`, which git ignores), and a session can be continued after a break. The ten questions are in [`study/questions.json`](study/README.md), with the answers, so nobody who takes part may read that file.

`python eval/analyse_study.py` then reports time, right and wrong answers, give-ups and the difference for each person. Four or six people should take part, not an odd number, so that both sets of questions are used equally often with the tool. Even if everybody were faster with the tool, with four people chance alone could explain it in 1 of 8 cases, with six in 1 of 32. The study can give a first impression, not a proof.

## More

- [Quoted answers](docs/quoted-answers.md): how the sentence is chosen, all results, limits.
- [Matching by meaning](docs/match-by-meaning.md): the plan, what was compared, how the numbers were chosen.
- [The first version](docs/quotes-by-words.md): quotes chosen by their words, with the results of that time.
- [Search, extraction and passage routing](docs/search-and-extraction.md): the search puts a right clause or page first for 36 of 40 questions. A separate tool that lists requirements ("not less than 850 mm") found 72% of them in 20 test passages, and 94% of what it listed was right.
- [Answers written by a language model](docs/generated-answers.md): the older, optional path (`POST /ask`). Automatic checks rejected every answer that the model wrote: 0 of 40 answerable questions got a shown answer. That is why the quoted clause is now the default.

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
python eval/check_readme.py              # the results in this page and in docs/ against the result files
python eval/eval_claim_guard.py --check  # the checks of the optional language-model path
python tests/mutate.py                   # plants bugs one by one; every one must fail a test
```

`tests/mutate.py` changes source files for a moment and restores them. Run it alone, with no editor, test, build or application using the checkout. With the official documents in place, `python eval/eval_quotes.py --all` measures the quotes on the development questions again.

## Limits

- Eight documents, in the editions that `sources.json` names. A newer edition needs a new `fetch`, and `eval/` must be run again.
- The first sentence can come from the right clause and still not hold the value that you need. Read the clause.
- The tool is often right without being sure, and sometimes sure and wrong. A question that the documents almost answer is the hardest case.
- A question with two parts often gets a quote for one part only. The page says so when the two parts ask for different kinds of values. Ask the parts one by one.
- Four guides have no clause numbers (both Green Mark guides, the lift guide and the owner's guide). They are cited by section and PDF page.
- Drawings are not read. A table is read cell by cell when lines are drawn around its cells, and by the height of the words otherwise. Then a cell with several lines can fall apart.
- The question sets are small and were written for this project.
