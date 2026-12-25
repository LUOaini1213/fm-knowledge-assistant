# FM Knowledge Assistant

Ask a question about a Singapore building or facilities-management code. The tool looks for the sentence that answers it and shows it word for word, with the clause number and a link that opens the PDF at the right page. It does not always find the right one; the results are below. It covers eight official documents, among them the Fire Code 2023 (SCDF), the Accessibility Code 2025 (BCA) and the Environmental Health Code 2024 (NEA). No language model writes the answer, and your question does not leave your computer.

中文：用英文输入一个关于新加坡建筑规范的问题，工具会查找能回答它的原文，给出条文编号，并在对应页打开 PDF。它不一定每次都找对。测试用了 50 道有答案的新问题：有 15 道，工具有把握并且答对；全部 50 道题里，有 28 道的正确原文出现在页面上（最多列出三处，已包括前面答对的题）。题目由 AI 助手编写，还没有工程师核对。使用数值前请先读条文。是否省时间还没有测过。

![The search page: a question, the quoted sentence with the value marked, an exception from the same clause, the clause number with a copy button, and a link to the PDF page](docs/search-page.png)

*The picture shows a small fictional code that comes with the project. It is not a real requirement.*

**What it does.** You ask in your own words, for example "How far must a cooling tower be from the neighbour's windows?". The tool compares the meaning of your question with every sentence, list item and table row of the documents. The best match is quoted, with the value marked. When several places may fit, up to three are shown to compare. When the tool is not sure, it says so and shows the three closest places. Text that the documents themselves call advice or an example is marked as such. One click, or the key `c`, opens the whole clause around a sentence.

**What was measured.** **65 new questions** were kept apart until the program was finished; 50 have an answer in the documents and 15 do not. An AI assistant wrote them in everyday words, and another one checked the answers against the PDFs. No engineer has checked them. The set was scored once, on 2026-12-25, with the code of commit `afac50f` ([how, and with which limits](docs/quoted-answers.md)). 29 of the 65 ask for a fact that a question used during development asks for too, so the last column gives the 36 others alone:

| Final questions | Result (95% interval) | Only the 36 others |
|---|---|---|
| The tool is sure, and its first quote has the right value and the right clause | 15 of 50 (18% to 45%) | 8 of 27 |
| The tool is sure, but its first quote is wrong | 7 of 50 (6% to 27%) | 5 of 27 |
| Of the answers shown as "best match", this many are right | 11 of 16 (41% to 89%) | 6 of 9 |
| The first sentence on the page is right, whether the tool is sure or not | 21 of 50 (28% to 57%) | 11 of 27 |
| The first sentence on the page is in the right clause | 25 of 50 (36% to 64%) | 13 of 27 |
| The right sentence is on the page, among up to three places | 28 of 50 (41% to 70%) | 15 of 27 |
| The documents have no answer, and the tool gives none | 14 of 15 (68% to 100%) | 9 of 9 |

- **"Best match" missed its aim.** At least 8 of 10 should be right; 5 of 16 were wrong. So use the tool to find the place, and read the clause before you use a value.
- **Better than the first version, which went by shared words.** On the same 50 questions it was sure and right for 5; now for 15 (better for 11, worse for 1). The first sentence on the page is right for 21 instead of 17, which can be chance.
- **After the scoring, faults in reading and quoting were fixed** that the scoring and two reviews had shown. The same questions now give 16 of 50 sure and right and 6 of 50 wrong. These numbers are no longer independent ([what was fixed](docs/quoted-answers.md#what-was-fixed-after-the-scoring)).

All 455 passages that the tool shows for the 237 development questions stand word for word on the PDF page that their link opens (or start there and run on to the next page).

**What is not known.**

- **Does it save time?** A small timing study with four or six people is planned: ten questions each, five with the PDFs alone and five with the tool ([guide for the person who runs it](docs/study-guide.md), [中文](docs/study-guide.zh.md)). The pages, the [questions](study/README.md) and the analysis are ready. **Not run yet.**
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

If another program uses port 8000, take another number, for example 8001. The page has one search box. `Enter` searches, `/` goes back to the box, and the button at the top right changes the interface to Chinese. Clauses stay in English, as published. The page loads nothing from the internet and answers only on your own computer.

## Use it with the official documents

```bash
pip install -r requirements.txt         # adds the search model's packages
python -m fmka.cli fetch                # official PDFs into data/raw, for local use only
python -m fmka.cli build                # reads and indexes them into data/processed/fmka.duckdb
uvicorn fmka.api:app --port 8000
```

`fetch` and the first `build` need an internet connection: the first for the PDFs (38 MB), the second for the search model (bge-small, 133 MB, which runs on the processor). After that the page works offline. `build` took 9 minutes on the processor of a laptop with other programs running and used up to 1.9 GB of memory. Most of the time goes into working out the meaning of 16,543 sentences, list items and table rows. The index is 25 MB. Allow up to 20 minutes on a busy computer; a graphics card makes it faster. The page took 18 seconds to start and used 1.0 GB of memory. If the model cannot be loaded, search uses keywords only, and the page says so. It then finds far less for questions in everyday words.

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

`python eval/analyse_study.py` then reports time, right and wrong answers, give-ups and the difference for each person. Four or six people should take part, not an odd number, so that both sets of questions are used equally often with the tool. The tool finds the answer to all ten questions, so the study does not measure the time that is lost when it misses. Even if everybody were faster with the tool, with four people chance alone could explain it in 1 of 8 cases, with six in 1 of 32. The study can give a first impression, not a proof.

## More

- [Quoted answers](docs/quoted-answers.md): how the sentence is chosen, all results, limits.
- [Matching by meaning](docs/match-by-meaning.md): the plan, what was compared, how the numbers were chosen, what became of the aims.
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
- The tool is often right without being sure, and sometimes sure and wrong. A question that the documents almost answer is the hardest case. A sentence about a neighbouring thing (a bin point instead of a bin centre) can be the best match.
- A question with two parts often gets a quote for one part only. The page says so when the two parts ask for different kinds of values. Ask the parts one by one.
- Four guides have no clause numbers (both Green Mark guides, the lift guide and the owner's guide). They are cited by section and PDF page.
- Drawings are not read. A table is read cell by cell when lines are drawn around its cells, and by the height of the words otherwise. Then a cell with several lines can fall apart.
- The question sets are small and were written for this project.
