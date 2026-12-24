# Quoted answers: how they are chosen, and how well that works

The tool answers a question by showing the sentence of the clause that holds the answer, word for word. This page says how that sentence is found and what the measurements say. How the numbers were chosen stands in [match-by-meaning.md](match-by-meaning.md). The first version, which compared words only, is kept as history in [quotes-by-words.md](quotes-by-words.md).

## How a quote is chosen

1. **Reading the PDFs.** Every document is read as statements: sentences, list items and table rows. A statement keeps the words that introduce it ("Every landing must:"), its clause number, its place in the clause ("a.(3)") and the PDF page it is printed on.
   - **Tables that are drawn with lines** are read cell by cell. A cell can hold several lines, and a header can have several rows ("Max Travel Distance (m) › One-way travel"). Other tables are read by the height of the words.
   - **Guides without clause numbers** are cited by section and page. Their printed section titles are kept as the heading of the sentences below them.
   - **A guide of questions and answers:** the printed question is the title of its answer. A question is never quoted as an answer.
2. **Meaning.** When the index is built, every statement gets a vector from a small language model (bge-small-en-v1.5), made from the title of the document, the titles above the statement, its lead-in and its words. Your question gets a vector too. The closer the two are, the closer the meaning.
3. **Words and kinds of quantity.** The share of your words that a statement contains is added with a weight. So is a small bonus when the statement has the kind of quantity that you ask for: "how wide" asks for a length, "how often" for a frequency. When you ask for no kind but give a quantity ("Does a 60 sq m room need ...?"), a limit of the same kind gets the bonus.
4. **Sure or not.** The tool is sure when the meaning of the best statement, plus twice its lead over the best statement of any other document, reaches a limit. Near misses often come up in several documents at once, so the lead tells more than the closeness alone. "How often must a chute be cleaned?" also needs the word "cleaned" in the quote.
5. **Best match, several fit, unsure.** When the tool is sure, the best place is shown as "best match". Places that are practically as good are shown beside it, three at most. Items of one list that are as good as each other form one quote. When the tool is not sure, the page says "No clear match. The documents may still cover this." and shows the three closest places without a marked value.
6. **What the quote does not say.** A quote with few of your words is marked as found by its meaning, so that you check whether it is about the same thing. Otherwise the words that are missing in the quote are named. When a question asks for two kinds of quantity and the quote has one, the page says which is missing.

| Rule | Value |
|---|---|
| Weight of the shared words (the meaning counts 1) | 0.40 |
| Bonus for the kind of quantity | 0.10 |
| Places this close to the best score are as good | 0.03 |
| Weight of the lead over the other documents | 2.0 |
| The tool is sure from this value on | 0.97 |
| Most items of one list in a quote | 3 |

A document can be named in front of the question: "Fire Code: how wide must an exit door be?" quotes only that document.

Three kinds of text are never quoted:

- **Titles, table headers, printed questions and contents pages.** They name a subject and say nothing about it.
- **Old text.** The Fire Code prints amendment tables with clauses as they were before a change.
- **Text that is not word for word.** Every statement is compared with the plain text of its page. If its words do not stand there in the same order, it is left out. The same holds for the words that introduce it. A list marker is shown only where the page prints it in front of these words; "(b) …" means that words of the item are left out in between.

| Document | Statements read | Never quoted, not word for word |
|---|---|---|
| Code of Practice for Fire Precautions in Buildings 2023 | 8269 | 4 |
| Code on Accessibility in the Built Environment 2025 (v1.1) | 1882 | 13 |
| Code of Practice on Environmental Health (2024 Edition) | 648 | 13 |
| Guide on Specifications for Outcome-Based Lift Maintenance Contracts v1.0 (2024) | 258 | 3 |
| Periodic Structural Inspection of Existing Buildings: Building Owner's Guide (Sep 2024) | 161 | 9 |
| Periodic Structural Inspection of Existing Buildings: Guidelines for Structural Engineers (Sep 2024) | 345 | 10 |
| Green Mark 2021 Maintainability Section: Existing Buildings Technical Guide v2.1 | 3449 | 21 |
| Green Mark 2021 Energy Efficiency Technical Guide R2.1 | 1510 | 63 |

The place inside a clause can be checked against the codes themselves, because they refer to parts of clauses ("Cl.2.2.13b.(7)(c)"). All such references lead to a part with the same name: 183 of 183 in the Fire Code and 16 of 16 in the Accessibility Code. The chapter titles shown above the clauses are those of the contents pages: 11 of 11 in the Fire Code and 9 of 9 in the Accessibility Code (`python eval/check_statements.py`).

## Results on the development questions

These questions were used to make the rules, so their counts are too good. The only independent result is that of the final questions in the [README](../README.md). An AI assistant wrote all questions; no engineer has checked them.

A quote counts as right when both are true: its clause is one of the expected ones, and every expected value stands in the quoted sentence as a quantity with its unit. In documents without clause numbers the PDF page takes the place of the clause; the next page counts too. "Before" is the first version, judged by the same script. Exact 95% intervals stand in the result files (`eval/results/quotes_*.json`).

| Everyday questions | Old hidden, before | Old hidden, now | Second development, before | Second development, now |
|---|---|---|---|---|
| The tool is sure, and its first quote has the right value and the right clause | 6 of 28 | 16 of 28 | 2 of 45 | 15 of 45 |
| The tool is sure, and its first quote is from the right clause | 6 of 28 | 16 of 28 | 3 of 45 | 17 of 45 |
| The tool is sure, but its first quote is wrong | 1 of 28 | 0 of 28 | 4 of 45 | 4 of 45 |
| Right among the answers shown as "best match" | 5 of 5 | 12 of 12 | 1 of 2 | 12 of 18 |
| The first sentence on the page is right, sure or not | 13 of 28 | 22 of 28 | 16 of 45 | 28 of 45 |
| The first sentence on the page is in the right clause | 18 of 28 | 23 of 28 | 24 of 45 | 35 of 45 |
| The right sentence is on the page, among up to three | 19 of 28 | 23 of 28 | 18 of 45 | 31 of 45 |
| The documents have no answer, and the tool gives none | 8 of 8 | 7 of 8 | 15 of 15 | 12 of 15 |

| Older questions | Development, before | now | Tuning, before | now | Test, before | now |
|---|---|---|---|---|---|---|
| The tool is sure, and its first quote has the right value and the right clause | 19 of 20 | 17 of 20 | 57 of 67 | 57 of 67 | 11 of 20 | 15 of 20 |
| The tool is sure, and its first quote is from the right clause | 19 of 20 | 17 of 20 | 57 of 67 | 59 of 67 | 14 of 20 | 19 of 20 |
| The tool is sure, but its first quote is wrong | 1 of 20 | 2 of 20 | 2 of 67 | 6 of 67 | 5 of 20 | 5 of 20 |
| Right among the answers shown as "best match" | 12 of 12 | 16 of 18 | 38 of 40 | 48 of 49 | 6 of 8 | 12 of 16 |
| The first sentence on the page is right, sure or not | 19 of 20 | 18 of 20 | 64 of 67 | 61 of 67 | 12 of 20 | 15 of 20 |
| The first sentence on the page is in the right clause | 19 of 20 | 18 of 20 | 64 of 67 | 63 of 67 | 16 of 20 | 19 of 20 |
| The right sentence is on the page, among up to three | 20 of 20 | 19 of 20 | 66 of 67 | 65 of 67 | 12 of 20 | 16 of 20 |
| The documents have no answer, and the tool gives none | 4 of 4 | 3 of 4 | 23 of 26 | 22 of 26 | 3 of 4 | 2 of 4 |

What the numbers say:

- **Questions in everyday words gain most.** They are what the change was made for. The older questions share words with the codes. There the first version was about as good, and it was less often sure and wrong.
- **The first sentence on the page is right far more often than the tool is sure.** Look at the unsure list. It is not a list of failures.
- **Finding the clause is easier than finding the sentence.** One click on "Read the whole clause", or the key `c`, shows the sentence among its neighbours, as printed.
- **Sure and wrong.** Among the everyday questions: wrong first quotes: none (old hidden) and d203, d210, d214, d235 (second development). The tool also gave an answer although the documents have no answer: h32 (old hidden) and n201, n202, n210 (second development). Most of these quotes are about the right subject and give another value, for example the distance of a charger from the floor instead of its distance from a staircase.

Every passage that the tool showed was compared with the PDF page that its link opens, with its list marker and its lead-in. Found word for word: 459 of 459 passages.

### Without the search model

The page also works when the search model cannot be loaded. Then the word rules of the first version decide, and the page says so. They miss most questions in everyday words:

| Without the search model | The first quote is right | The first quote is wrong | The right sentence is on the page | No answer in the documents, none given |
|---|---|---|---|---|
| Development | 19 of 20 | 1 of 20 | 20 of 20 | 4 of 4 |
| Tuning | 54 of 67 | 5 of 67 | 64 of 67 | 20 of 26 |
| Test | 12 of 20 | 5 of 20 | 12 of 20 | 4 of 4 |
| Old hidden | 7 of 28 | 1 of 28 | 15 of 28 | 8 of 8 |
| Second development | 2 of 45 | 2 of 45 | 23 of 45 | 15 of 15 |

The small fictional code that comes with the project is always searched in this way, so that it can be tried without the model.

## Limits

- The question sets are small and were written for this project. They say little about questions of another kind.
- A question with two parts often gets a quote for one part only. Ask the parts one by one.
- The tool compares a question with one statement at a time. A rule and its exception can stand in two sentences or in two clauses.
- A question about a special case ("in the wheelchair shower") can get the general rule, and the other way round.
- Drawings are not read. Values that stand only in a drawing are not found.
- A table without lines around its cells is read by the height of the words. A cell with several lines can then fall apart.
- A paragraph that closes a list but is indented like its last item is counted to that item, for example the closing sentence of clause 4.3.1 of the engineers' guidelines.

## Score other questions

```bash
python eval/eval_quotes.py --questions my_questions.jsonl --out my_result.json
```

The file has the format of [`eval/questions.jsonl`](../eval/questions.jsonl) or of [`eval/questions_dev2.jsonl`](../eval/questions_dev2.jsonl). `python eval/eval_quotes.py --final FILE` scores questions that were kept apart until the end. It works only once and only with committed code.
