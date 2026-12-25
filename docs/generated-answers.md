# Answers written by a language model (optional path)

The default answer of this project is a quoted clause ([quoted-answers.md](quoted-answers.md)). This page is about the older, optional path: a language model writes an answer, and a guard decides whether it is shown. It is kept because the measurements explain why the default changed.

**Status (measured 2026-10-14 with qwen2.5:3b):** the guard withheld every generated answer. 0 of 40 answerable questions got a shown answer, although 33 and 34 of the 40 drafts (two runs) stated the expected values with a gold citation; 8 of 8 unanswerable questions were refused and no wrong answer was shown. An answer path of this kind needs a model that quotes the source more closely, or a guard that recognises paraphrased subjects without letting subject transfer through.

How it works:

- **Grounded answers:** a draft is shown only if all of these hold:
  - it cites the supplied passages;
  - recognized numeric values appear in cited passages, with no unsupported numeric expressions;
  - each supported quantitative statement has local citations and matches the source quantity's value, unit, comparator and lexical subject; an unbound or ambiguous quantity is unverified. A citation binds to the one sentence next to it, whether it is written after the sentence ("X [1].", "X. [1]") or before it ("[1] X.", "According to [1], X.");
  - the question is close enough to the corpus.
  Low similarity or `NOT_FOUND` yields an abstention. A draft that fails validation is withheld with `unverified` status, which means the draft failed the checks, not that the corpus lacks the answer. CLI/API do not publish that draft; the Python `Answer.text` retains it for internal evaluation.
- **LLM:** any OpenAI-compatible endpoint. The evaluation uses a local 3B model (qwen2.5:3b through Ollama on a 4 GB GPU), so no data leaves the machine and no key is needed. DeepSeek or Azure OpenAI can be used through the same client, but neither was tested here.

To try it, set the endpoint and ask through the command line or `POST /ask`:

```bash
FMKA_LLM_BASE_URL=http://localhost:11434/v1 FMKA_LLM_MODEL=qwen2.5:3b-16k python -m fmka.cli ask "What is the minimum clear width of an exit door?"
FMKA_LLM_BASE_URL=... python eval/run_eval.py
python eval/eval_claim_guard.py --check   # offline synthetic checker comparison; no model or corpus
```

In PowerShell, set the variables with `$env:FMKA_LLM_BASE_URL = "http://localhost:11434/v1"` (and likewise `FMKA_LLM_MODEL`) instead of the inline `VAR=value` prefix.

## Grounded answering (48 questions)

The set has 40 answerable questions and 8 that the corpus does not cover. Each unanswerable question was checked by keyword search to have no answer in the corpus, and several are deliberate near misses: the codes have cooling-tower siting rules but no cleaning interval, and toilet illuminance but not office illuminance.

The questions are split into a development set (q01–q20, u01–u04) and a test set (q21–q40, u05–u08). The abstention threshold (0.725 cosine) and the archived v2–v4 fixes were chosen from development errors. The 2026-10-14 citation-placement fix came from an independent test of the app and from development drafts.

An answer counts as correct only if it states the expected values **and** cites a gold clause.

The first table below was measured on 2026-10-14, in two runs with the current guard. The table of runs v1 to v4 was measured before the quantity/citation guard was added on 2026-10-10. It is kept as history and does not describe the current system.

### Guard at `e091712`, measured 2026-10-14

The model is qwen2.5:3b-16k through Ollama at temperature 0, on a GTX 1650 that another job was also using. Requests that timed out were sent again unchanged. The table also scores each model draft, whether or not it was shown. Per-question records, without draft text, are in [`eval/results/qa_runs_2026-10-14.json`](../eval/results/qa_runs_2026-10-14.json).

| Guard | Run | Shown and correct (dev / test) | Shown but wrong | Withheld as unverified (dev / test) | Answerable abstained | Drafts correct with gold citation (dev / test) | Unanswerable abstained / 8 |
|---|---|---|---|---|---|---|---|
| `13a209d`, before the citation-placement fix | 1 | 0 / 0 | 0 | 19 / 19 | 2 | 18 / 16 | 8 |
| `e091712` (measured 2026-10-14) | 1 | 0 / 0 | 0 | 18 / 19 | 3 | 17 / 16 | 8 |
| `e091712` (measured 2026-10-14) | 2 | 0 / 0 | 0 | 18 / 20 | 2 | 17 / 17 | 8 |

Later code was not re-measured. The only guard change after `e091712` (in `427472b`) also rejects any remaining mathematical symbol such as ≠, ± or ≈, in answers and sources. It can only withhold more drafts, so "0 shown" still holds; the withheld and draft counts belong to `e091712`.

What the measurement shows:

- **The measured guard shows no generated answer.** In both runs, none of the 40 answerable questions got a shown answer. All 8 unanswerable questions were refused and no wrong answer was shown. When a draft is withheld, `/ask` returns the withheld message with references to the cited and retrieved clauses.
- **The model's drafts are mostly right.** 33 and 34 of the 40 drafts state the expected values and cite a gold clause. The guard withholds all of them.
- **Citation placement was one cause, and it is fixed.** The model usually writes the citation before the sentence ("[1] A spiral staircase ..."), while the guard bound a citation only to the text before it. Before the fix, 29 of 40 drafts had a statement with no valid local citation. A citation now binds to the one sentence next to it, on either side, and sentence-initial phrases such as "According to [1]," count as citations. After the fix, 12 and 13 of 40 drafts still have an uncited statement. In most of these the model cites only the first sentence of a multi-sentence answer, and the guard refuses the rest by design.
- **The quantity grammar is now the limiting check.** As a diagnostic, each run's drafts were rescored with every sentence credited with every citation in its draft. This binding is deliberately too permissive and is not used by the system. Even so, only 1 of the 33 or 34 correct drafts passes, and 1 wrong draft also passes. Most correct drafts paraphrase the source, and the subject check requires the source clause's own wording. Others state two quantities in one sentence ("1500 mm by 1750 mm") or a quantity the grammar does not parse. These checks are what keep subject-transfer errors out, so they have not been loosened to raise the answer rate.
- **Run-to-run variation.** The two runs differ in the text of 10 of the 48 drafts, in the status of 1 question (q29 abstained as NOT_FOUND in run 1 and was withheld in run 2), and in the correctness of 1 draft.

### History: before the quantity/citation guard (archived, measured before 2026-10-10)

These runs used the earlier numeric-membership check, which accepted any number found in a cited passage. [`eval/results/qa_runs.json`](../eval/results/qa_runs.json) keeps them unchanged.

| Run | Change | Test: correct / 20 | Test: shown but wrong | Unanswerable abstained / 8 |
|---|---|---|---|---|
| v1 | first run | 14 | 3 | 8 |
| v2 | numbers in the passage header count as sourced; retry once when the model forgets to cite | 16 | 1 | 8 |
| v3 | the retry prompt shows "[1]" instead of the literal "[n]" that the model had copied | 18 | 2 | 8 |
| v4 | tokenizer splits clause numbers from words ("cl.2.3.9" → "cl", "2.3.9") | 17 | 2 | 8 |

Notes on the archived runs:

- **q36 gold widened after v1.** The fix in v2 also added a second gold passage to q36, because page 70 states the same 1.45 baseline.
- **Run-to-run variation.** v3 and v4 differ by one test question with the same model and near-identical code.
- **What the checks caught** in v4:
  - q09: the model invented "1:8". The number check withheld it.
  - q39: an extra number, "5000", appeared that is not in the cited passage. The answer was withheld.
- **The two wrong answers** in v4:
  - q38 is incomplete: it gives the ±5% tolerance but not the 80% condition.
  - q33 describes the evaluation framework without the literal "KPI" that the metric looks for.

**An archived failure of numeric membership.** Asked "How often must cooling towers be cleaned?" at a looser threshold (0.70), the model answered "every 12 months" and cited NEA clause 3.4. That clause gives 12 months for kitchen exhaust ducts, not for cooling towers. The old number check passed because "12" was in the cited passage. At the default threshold of 0.725 the question was refused, because its best match scored 0.712. This failure is why the quantity/citation guard exists. The guard is tested with synthetic examples of subject transfer and subjectless quantity fragments.

I tried two further checks against this failure:

- **Word overlap between the question and the sentence holding the number** could not separate right from wrong. Some correct answers scored 0.08, while this wrong answer scored 0.25.
- **A second LLM check** is available as `strict=True`. In the earlier whole-answer experiment, the 3B model rejected this case, but also rejected 7 of 34 correct answers and neither of the two wrong ones, so it remains off by default. The current implementation checks locally cited claims separately and requires every claim to be covered. Its model accuracy has not been measured again.

## Offline quantity-binding challenge cases

[The authored suite](../eval/claim_guard_cases.jsonl) contains 34 incorrect bindings, 24 correct examples and two unscored policy boundaries. It covers unit and object transfers, changed comparisons, local citation swaps, metadata borrowing, multiple quantities, supported number spellings and unsupported forms. Since 2026-10-14 it also covers citations written before their sentence ("[1] X.", bullets, "According to [1], X."), with swapped, borrowed and doubly used leading citations among the incorrect bindings. Examples were written for checker review, not sampled from the corpus or produced by a model.

`python eval/eval_claim_guard.py` compares the frozen `8b8591f` numeric-membership checker with the current checker. [The report](../eval/results/claim_guard.json) records every acceptance/refusal and both source fingerprints. `--check` reproduces the report without writing and fails if any incorrect challenge example is accepted. Correct examples refused by the conservative policy are recorded separately; neither this suite nor its rejection rate is a new LLM quality score.

| Checker | Incorrect examples rejected / 34 | Correct examples accepted / 24 | Correct examples refused / 24 |
|---|---|---|---|
| Frozen numeric membership (`8b8591f`) | 3 | 24 | 0 |
| Current quantity/citation guard | 34 | 24 | 0 |

Both unscored boundaries are conservatively refused: an omitted applicability condition and a logically weaker comparator. Zero refusals in these authored positive examples does not establish a production refusal rate; unfamiliar but valid paraphrases can still be withheld.

## Answer interface and limits

`POST /ask` returns `answer` only for `status="answered"`. Other states return `answer: null` with a `message`. In `extractive` mode, `extracts` contains the readable passage text and its document, clause and page reference. `sources_considered`, `citations` and `problems` remain available for diagnosis. A client should use the status rather than treating any nonempty field as a verified answer.

The shared numeric scanner recognizes decimal and scientific literals, grouped thousands, complete multi-level clause IDs, and English cardinals through millions with digit words after `point`. It normalizes equivalent spellings without authorizing component words of a compound number. The additional guard binds supported quantities to local citations, canonical unit aliases, exact comparators and ordered lexical subjects/predicates. It does not convert units, infer arbitrary synonyms, resolve pronouns or reconstruct an omitted subject from the question. Reference-only metadata numbers are checked against their local citations; a page number or year cannot supply a physical quantity. Detected unsupported quantitative grammar is withheld, and no-client extractive mode still returns readable original passages. Arbitrary languages, unrecognized number spellings and general factual assertions remain outside this bounded parser.

Matching a quantity tuple does not prove that a source's conditions, exceptions or broader context apply to the question. Non-quantitative factual entailment is outside the deterministic guard. Exact comparator matching can conservatively refuse a logically weaker paraphrase. The two explicit challenge boundaries make these limits visible; optional model judging also provides no proof of correctness.

Abstention on this path relies on a similarity threshold chosen on 24 development questions, and the answerable and unanswerable similarity ranges overlap (0.689–0.893 against 0.683–0.741).
