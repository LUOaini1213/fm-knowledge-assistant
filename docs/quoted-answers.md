# Quoted answers: how they are chosen, and how well that works

The tool answers a question by showing the sentence of the clause that holds the answer, word for word. This page says how that sentence is found and what the measurements say. How the numbers were chosen stands in [match-by-meaning.md](match-by-meaning.md). The first version, which went by shared words, is kept as history in [quotes-by-words.md](quotes-by-words.md).

## How a quote is chosen

1. **Reading.** Every document is read as statements: sentences, list items and table rows. A statement keeps the words that introduce it ("Every landing must:"), its clause number, its place in the clause ("a.(3)") and its PDF page.
2. **Meaning.** When the index is built, a small language model (bge-small-en-v1.5) turns every statement into a list of numbers that stands for its meaning. It reads the title of the document, the titles above the statement, its lead-in and its words. Your question is treated in the same way. The closer the two lists are, the closer the meaning.
3. **Words and kinds of quantity.** The share of your words that a statement contains is added with a weight. So is a small bonus when the statement has the kind of quantity that you ask for: "how wide" asks for a length, "how often" for a frequency. When you ask for no kind but give a quantity ("Does a 60 sq m room need ...?"), a limit of the same kind gets the bonus.
4. **Sure or not.** If a second document has a sentence that fits almost as well, the first one is often wrong. So the tool looks at how close the best sentence is in meaning and at how far it is ahead of every other document. It is sure when the two together reach a limit. "How often must a chute be cleaned?" also needs the word "cleaned" and an interval in the quote.
5. **Best match, several places, not sure.** When the tool is sure, the best place is shown as "best match". Places that are practically as good are shown beside it, three at most. When the tool is not sure, the page says so and shows the three closest places without a marked value.
6. **What you have to check.** A quote with few of your words is marked as found by its meaning. Otherwise the words that are missing in the quote are named. When a question asks for two kinds of quantity and the quote has one, the page says which is missing. Other values of the same kind in the same item are shown at once. Text that the documents call advice or an example is marked as such, and an example is never given as the answer.

| Rule | Value |
|---|---|
| Weight of the shared words (the meaning counts 1) | 0.40 |
| Bonus for the kind of quantity | 0.10 |
| Places this close to the best score are as good | 0.03 |
| Weight of the lead over the other documents | 2.0 |
| The tool is sure from this value on | 0.97 |
| Most items of one list in a quote | 3 |

A document can be named in front of the question: "Fire Code: how wide must an exit door be?" quotes only that document.

## Results on the final questions

65 questions were kept apart until the program was finished ([`eval/questions_final.jsonl`](../eval/questions_final.jsonl)). An AI assistant that did not build the tool wrote them in everyday words. A second AI assistant compared all values, clauses and pages with the PDFs before it saw any output of the tool, and added one further right place. No engineer has checked them. The second assistant then scored them once, on 2026-12-25, with the code of commit `afac50f`. [`eval/questions_final_notes.json`](../eval/questions_final_notes.json) holds these facts and the correction.

A quote counts as right when both are true: its clause is one of the expected ones, and every expected value stands in the quoted sentence as a quantity with its unit. In documents without clause numbers the PDF page takes the place of the clause; the next page counts too.

**The result is the middle column.** The first version was asked the same questions and judged by the same script. The last column is a second scoring of the same questions after faults had been fixed. It is not independent, because the answers had been seen by then.

| Final questions | First version | Result (95% interval) | After the fixes |
|---|---|---|---|
| The tool is sure, and its first quote has the right value and the right clause | 5 of 50 | 15 of 50 (18% to 45%) | 16 of 50 |
| The tool is sure, and its first quote is from the right clause | 6 of 50 | 17 of 50 (21% to 49%) | 17 of 50 |
| The tool is sure, but its first quote is wrong | 3 of 50 | 7 of 50 (6% to 27%) | 6 of 50 |
| Right among the answers shown as "best match" | 4 of 4 | 11 of 16 (41% to 89%) | 12 of 14 |
| The first sentence on the page is right, sure or not | 17 of 50 | 21 of 50 (28% to 57%) | 23 of 50 |
| The first sentence on the page is in the right clause | 22 of 50 | 25 of 50 (36% to 64%) | 26 of 50 |
| The right sentence is on the page, among up to three places | 21 of 50 | 28 of 50 (41% to 70%) | 30 of 50 |
| The documents have no answer, and the tool gives none | 13 of 15 | 14 of 15 (68% to 100%) | 15 of 15 |

**Better or chance?** Each question was answered by both versions, so they can be compared one by one:

| The result against the first version | Better for | Worse for | Chance alone would give a gap like this in |
|---|---|---|---|
| Sure and right | 11 | 1 | 0.6% of cases |
| First sentence on the page right | 8 | 4 | 39% of cases |
| Right sentence on the page | 10 | 3 | 9% of cases |

The clear gain is that the tool is now sure more often when it is right. That it also puts the sentences in a better order is not proven.

**How new are these questions?** 29 of the 65 ask for a fact that a development question asks for too, in other words. Most of these development questions were written at the same time, by another assistant. The builder did not see the final questions, but faults that these facts showed were worked on. The second assistant listed the pairs before the scoring. The 36 others are the stricter test:

| Result, by group | About new facts | About facts that a development question asks for too |
|---|---|---|
| The tool is sure, and its first quote has the right value and the right clause | 8 of 27 | 7 of 23 |
| The tool is sure, but its first quote is wrong | 5 of 27 | 2 of 23 |
| Right among the answers shown as "best match" | 6 of 9 | 5 of 7 |
| The first sentence on the page is right, sure or not | 11 of 27 | 10 of 23 |
| The right sentence is on the page, among up to three places | 15 of 27 | 13 of 23 |
| The documents have no answer, and the tool gives none | 9 of 9 | 5 of 6 |

**The wrong first quotes:** k05, k10, k14, k16, k23, k41, k47. Three of them gave a number that would mislead (k10, k23, k47). Two gave the right number by chance, from a rule about something else (k14, k16). Two were in the right clause but did not hold the answer (k05, k41). For one question without an answer (m06) the tool marked "daily" in a sentence about the daily amount of refuse. Three places that count as right can mislead: one marked a value from another bullet (k39), and two in unsure lists lacked what is needed to understand them (k07, k22). The second assistant judged this; no engineer did.

## What was fixed after the scoring

The scoring and two reviews by AI assistants showed faults. They were fixed on the same day. **No weight and no limit of the ranking was changed.**

- **Reading.**
  - Advice in the Accessibility Code stood under the words of the rule above it. A recommended 22 N for sliding doors was shown under "swing doors must not be more than:". Now it stands under "Advisory to clause 4.4.10", as printed.
  - Table 11A of the Fire Code lost its name after two pages, and list markers inside its cells became parts of a clause. Its rows were cited with clause numbers that do not exist.
  - Some items of the Fire Code were cited with a wrong place, for example in clauses 6.4.7, 7.4.5 and 9.8.5: a note had interrupted their list, or "(i)" was read as the ninth letter.
  - In many tables the lines of one cell were read as separate cells, because a coloured background stands behind each line.
  - Bullets that are dashes ran together.
- **Quoting.** Example tables and worked examples were quoted like requirements. "How often do we have to wash the chute?" was not read as "how often must it be washed?", and "daily" in "total daily refuse output" counted as an interval. An answer to "how often" now needs the action and an interval. "Between what heights ...?" was not read as a question for a length.
- **Page.** The key `c` opened the clause, but the quoted sentence often stood outside of the window.

What the fixes changed, on every set. The tool was sure, and its first quote was right or wrong:

| Set | Sure and right: at the scoring | now | Sure but wrong: at the scoring | now | "Best match" right: at the scoring | now | No answer, none given: at the scoring | now |
|---|---|---|---|---|---|---|---|---|
| Final questions | 15 of 50 | 16 of 50 | 7 of 50 | 6 of 50 | 11 of 16 | 12 of 14 | 14 of 15 | 15 of 15 |
| Development | 17 of 20 | 18 of 20 | 2 of 20 | 2 of 20 | 16 of 18 | 17 of 19 | 3 of 4 | 3 of 4 |
| Tuning | 57 of 67 | 58 of 67 | 6 of 67 | 5 of 67 | 48 of 49 | 49 of 50 | 22 of 26 | 22 of 26 |
| Test | 15 of 20 | 15 of 20 | 5 of 20 | 5 of 20 | 12 of 16 | 12 of 16 | 2 of 4 | 2 of 4 |
| Old hidden | 16 of 28 | 16 of 28 | 0 of 28 | 0 of 28 | 12 of 12 | 12 of 12 | 7 of 8 | 7 of 8 |
| Second development | 15 of 45 | 15 of 45 | 4 of 45 | 4 of 45 | 12 of 17 | 12 of 17 | 12 of 15 | 12 of 15 |

The counts hardly move, because most of these faults showed in what stood around the quote: a false clause number, a wrong lead-in, a missing table header.

## Results on the development questions

These questions were used to make the rules, so their counts are too good. "Before" is the first version, judged by the same script; "now" is the present version. Exact 95% intervals stand in the result files (`eval/results/quotes_*.json`). The counts at the time of the final scoring are in [`eval/results/at_final_scoring.json`](../eval/results/at_final_scoring.json).

| Everyday questions | Old hidden, before | Old hidden, now | Second development, before | Second development, now |
|---|---|---|---|---|
| The tool is sure, and its first quote has the right value and the right clause | 6 of 28 | 16 of 28 | 2 of 45 | 15 of 45 |
| The tool is sure, and its first quote is from the right clause | 6 of 28 | 16 of 28 | 3 of 45 | 17 of 45 |
| The tool is sure, but its first quote is wrong | 1 of 28 | 0 of 28 | 4 of 45 | 4 of 45 |
| Right among the answers shown as "best match" | 5 of 5 | 12 of 12 | 1 of 2 | 12 of 17 |
| The first sentence on the page is right, sure or not | 13 of 28 | 22 of 28 | 16 of 45 | 27 of 45 |
| The first sentence on the page is in the right clause | 18 of 28 | 23 of 28 | 24 of 45 | 34 of 45 |
| The right sentence is on the page, among up to three places | 19 of 28 | 23 of 28 | 18 of 45 | 32 of 45 |
| The documents have no answer, and the tool gives none | 8 of 8 | 7 of 8 | 15 of 15 | 12 of 15 |

| Older questions | Development, before | now | Tuning, before | now | Test, before | now |
|---|---|---|---|---|---|---|
| The tool is sure, and its first quote has the right value and the right clause | 19 of 20 | 18 of 20 | 57 of 67 | 58 of 67 | 11 of 20 | 15 of 20 |
| The tool is sure, and its first quote is from the right clause | 19 of 20 | 18 of 20 | 57 of 67 | 60 of 67 | 14 of 20 | 19 of 20 |
| The tool is sure, but its first quote is wrong | 1 of 20 | 2 of 20 | 2 of 67 | 5 of 67 | 5 of 20 | 5 of 20 |
| Right among the answers shown as "best match" | 12 of 12 | 17 of 19 | 38 of 40 | 49 of 50 | 6 of 8 | 12 of 16 |
| The first sentence on the page is right, sure or not | 19 of 20 | 18 of 20 | 64 of 67 | 62 of 67 | 12 of 20 | 15 of 20 |
| The first sentence on the page is in the right clause | 19 of 20 | 18 of 20 | 64 of 67 | 64 of 67 | 16 of 20 | 19 of 20 |
| The right sentence is on the page, among up to three places | 20 of 20 | 19 of 20 | 66 of 67 | 65 of 67 | 12 of 20 | 16 of 20 |
| The documents have no answer, and the tool gives none | 4 of 4 | 3 of 4 | 23 of 26 | 22 of 26 | 3 of 4 | 2 of 4 |

What the numbers say:

- **Questions in everyday words gain most.** They are what the change was made for. The older questions share words with the codes. There the first version was about as good, and it was less often sure and wrong.
- **The first sentence on the page is right far more often than the tool is sure.** Look at the unsure list. It is not a list of failures.
- **Finding the clause is easier than finding the sentence.** One click on "Read the whole clause", or the key `c`, shows the sentence among its neighbours, as printed.
- **Sure and wrong.** Among the everyday questions: wrong first quotes: none (old hidden) and d203, d210, d214, d235 (second development). The tool also gave an answer although the documents have no answer: h32 (old hidden) and n201, n202, n210 (second development). Most of these quotes are about the right subject and give another value, for example the distance of a charger from the floor instead of its distance from a staircase.

### Without the search model

The page also works when the search model cannot be loaded. Then the word rules of the first version decide, and the page says so. They miss most questions in everyday words:

| Without the search model | The first quote is right | The first quote is wrong | The right sentence is on the page | No answer in the documents, none given |
|---|---|---|---|---|
| Development | 19 of 20 | 1 of 20 | 20 of 20 | 4 of 4 |
| Tuning | 55 of 67 | 4 of 67 | 65 of 67 | 20 of 26 |
| Test | 12 of 20 | 5 of 20 | 12 of 20 | 4 of 4 |
| Old hidden | 7 of 28 | 1 of 28 | 16 of 28 | 8 of 8 |
| Second development | 2 of 45 | 2 of 45 | 24 of 45 | 15 of 15 |

The small fictional code that comes with the project is always searched in this way, so that it can be tried without the model.

## How the documents are read, and what was checked

- **Tables that are drawn with lines** are read cell by cell. A cell can hold several lines, and a header can have several rows ("Max Travel Distance (m): One-way travel"). Other tables are read by the height of the words.
- **Guides without clause numbers** are cited by section and page. Their printed section titles are kept as the heading of the sentences below them. "Worked Example 2" stands above everything that follows it in its section.
- **A guide of questions and answers:** the printed question is the title of its answer.

Three kinds of text are never quoted:

- **Titles, table headers, printed questions and contents pages.** They name a subject and say nothing about it.
- **Old text.** The Fire Code prints amendment tables with clauses as they were before a change.
- **Text that is not word for word.** Every statement is compared with the plain text of its page. If its words do not stand there in the same order, it is left out. The same holds for the words that introduce it. A list marker is shown only where the page prints it in front of these words; "(b) …" means that words of the item are left out in between.

| Document | Statements read | Never quoted, not word for word |
|---|---|---|
| Code of Practice for Fire Precautions in Buildings 2023 | 8261 | 4 |
| Code on Accessibility in the Built Environment 2025 (v1.1) | 1882 | 13 |
| Code of Practice on Environmental Health (2024 Edition) | 651 | 13 |
| Guide on Specifications for Outcome-Based Lift Maintenance Contracts v1.0 (2024) | 272 | 3 |
| Periodic Structural Inspection of Existing Buildings: Building Owner's Guide (Sep 2024) | 161 | 9 |
| Periodic Structural Inspection of Existing Buildings: Guidelines for Structural Engineers (Sep 2024) | 384 | 10 |
| Green Mark 2021 Maintainability Section: Existing Buildings Technical Guide v2.1 | 3451 | 22 |
| Green Mark 2021 Energy Efficiency Technical Guide R2.1 | 1481 | 59 |

**Every passage that the tool showed** for the development questions was compared with the PDF page that its link opens, with its list marker, its lead-in and what stands beside it. Found word for word: 455 of 455 passages. For the final questions it was 160 of 160 at the scoring and 164 of 164 after the fixes.

**The place inside a clause** can be checked against the codes themselves, because they refer to parts of clauses ("Cl.2.2.13b.(7)(c)"). All such references lead to a part with the same name: 183 of 183 in the Fire Code and 16 of 16 in the Accessibility Code. No code should have a place with two list markers of the same style, such as "(b)(2)(a)". 10 such places are left. All were looked at: three come from a misprint in the Fire Code ("(b)" for "b."), five are labels in drawings, and two are printed like that in the Environmental Health Code. The chapter titles shown above the clauses are those of the contents pages: 11 of 11 in the Fire Code and 9 of 9 in the Accessibility Code (`python eval/check_statements.py`).

## Limits

- The question sets are small and were written for this project. They say little about questions of another kind.
- A question with two parts often gets a quote for one part only. Ask the parts one by one.
- The tool compares a question with one statement at a time. A rule and its exception can stand in two sentences or in two clauses.
- A question about a special case ("in the wheelchair shower") can get the general rule, and the other way round.
- "Best match" can be about a neighbouring thing. "Is a water tap needed in the bin centre?" gets a sentence about bin points. The page names the words that the sentence does not have.
- A list item of fewer than four words and without a number ("Loading docks") is never quoted, even when it is the whole answer.
- Drawings are not read. Values that stand only in a drawing are not found.
- A table without lines around its cells is read by the height of the words. A cell with several lines can then fall apart. Rows of one table are shown as separate cards.
- A paragraph that closes a list but is indented like its last item is counted to that item, for example the closing sentence of clause 4.3.1 of the engineers' guidelines.

## Score other questions

```bash
python eval/eval_quotes.py --questions my_questions.jsonl --out my_result.json
```

The file has the format of [`eval/questions.jsonl`](../eval/questions.jsonl) or of [`eval/questions_dev2.jsonl`](../eval/questions_dev2.jsonl). `python eval/eval_quotes.py --final FILE` scored the questions that were kept apart. It works only once and only with committed code. The scorer of that commit read further right places only as pairs, so 17 questions had to be brought into that form first. The present scorer reads both forms. `--version FOLDER` judges the answers of another checkout of the program.
