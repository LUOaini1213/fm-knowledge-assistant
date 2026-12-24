# The first version: quotes chosen by their words

**This page is history, kept with its numbers.** It describes the version of 2026-12-24 and 2026-12-25 (commit `96e1a5a`), which chose a sentence by the words that it shares with the question. It found few answers to questions in everyday words. The present version compares meanings: [quoted-answers.md](quoted-answers.md) and [match-by-meaning.md](match-by-meaning.md).

The word rules are still in use in two places: when the search model cannot be loaded, and for the small fictional code. The documents are read in a better way now, so the counts on this page are not those of the present version. The result files stand in [`eval/results/first_round`](../eval/results/first_round).

## How a quote is chosen

1. **Reading the PDFs.** Every document is read as statements: sentences, list items and table rows. A statement keeps the words that introduce it ("Every landing must:"), its clause number, its place in the clause ("a.(3)") and the PDF page it is printed on. Text is read by its position on the page, so a list marker stays with its item and the cells of a table row stay together. A paragraph that starts below the marker of a finished item no longer belongs to that item.
2. **Word cover.** Every statement gets a cover score from 0 to 1: the share of the question's words that it contains. Rare words count more. Words that stand only in the lead-in, the clause title or the document title count less. Word endings are cut ("inspected", "inspection"), a short list turns everyday words into the words of the codes ("flat" into "residential"), and abbreviations are read from the documents themselves ("Certificate of Conformity (CoC)").
3. **The right kind of quantity.** "How wide" asks for a length, "how often" for a frequency ("once a year", "every 6 months"). Only a statement with that kind of quantity can answer. A question such as "How often must a chute be cleaned?" also needs the word "cleaned", so an interval for something else is no answer. In a table row a cell is marked only if it, or its column header, has the kind that was asked for. "What does ... mean?" asks for no quantity; the sentence that defines the term comes first.
4. **Search.** The hybrid search ([search-and-extraction.md](search-and-extraction.md)) finds clauses by meaning. The clauses that it ranks first get a small bonus.
5. **One, several or no clear match.** The best statement of each clause is a candidate. The first is shown, and up to two more if they score nearly as well. When even the first covers too little of the question, the page says "No clear match. The documents may still cover this." and shows up to three sentences that come closest, marked as unsure and without a marked value. If the search did not find the clause of the best statement, nearly all words of the question must match. "Not found in these documents" is left for questions of which no word stands in the documents.
6. **What the quote does not say.** Words of the question that are not in the quoted sentence are named, and words that stand only in the heading or the lead-in are named apart. Words such as "often" or "maximum" are left out, because the kind of quantity is checked anyway. When a question asks for two kinds of quantity and the quote has one, the page says which is missing.

A document can be named in front of the question: "Fire Code: how wide must an exit door be?" searches only that document.

Three kinds of text are never quoted:

- **Titles and contents pages.** They name a subject and say nothing about it.
- **Old text.** The Fire Code prints amendment tables with clauses as they were before a change.
- **Text that is not word for word.** Every statement is compared with the plain text of its page. If its words do not stand there in the same order, for example because two table columns ran into each other, it is left out. The same holds for the words that introduce it. A list marker is shown only where the page prints it in front of these words; "(b) …" means that words of the item are left out in between.

| Document | Statements read | Never quoted, not word for word |
|---|---|---|
| Code of Practice for Fire Precautions in Buildings 2023 | 9543 | 15 |
| Code on Accessibility in the Built Environment 2025 (v1.1) | 1986 | 11 |
| Code of Practice on Environmental Health (2024 Edition) | 664 | 15 |
| Guide on Specifications for Outcome-Based Lift Maintenance Contracts v1.0 (2024) | 310 | 13 |
| Periodic Structural Inspection of Existing Buildings: Building Owner's Guide (Sep 2024) | 162 | 10 |
| Periodic Structural Inspection of Existing Buildings: Guidelines for Structural Engineers (Sep 2024) | 346 | 10 |
| Green Mark 2021 Maintainability Section: Existing Buildings Technical Guide v2.1 | 3729 | 129 |
| Green Mark 2021 Energy Efficiency Technical Guide R2.1 | 1972 | 63 |

The place inside a clause can be checked against the codes themselves, because they refer to parts of clauses ("Cl.2.2.13b.(7)(c)"). All such references lead to a part with the same name: 183 of 183 in the Fire Code and 16 of 16 in the Accessibility Code. The chapter titles shown above the clauses are those of the contents pages: 11 of 11 in the Fire Code and 9 of 9 in the Accessibility Code (`python eval/check_statements.py`).

## How the rules were fixed

The rules and numbers were fixed on 2026-12-24, before the test and the hidden questions were scored. After these scorings some faults were fixed on 2026-12-25 (see below). None of the numbers in the table was changed.

- **Development questions:** q01 to q20 and u01 to u04 of the old question set. They cover only two of the eight documents.
- **Tuning questions** ([`eval/questions_tuning.jsonl`](../eval/questions_tuning.jsonl)): 93 more questions written for this step, so that all eight documents take part. 67 have an answer; most are about sentences drawn at random. 26 are near misses that the documents do not answer, checked by keyword search. The first 59 were written before the rules were settled. The other 34 were written without looking at the tool's answers and then used to find mistakes. Two answer keys were widened after a run, because another clause gives the same value (t32, c15).
- **Test questions:** q21 to q40 and u05 to u08. They were not read while the rules were made, and they were scored once, on 2026-12-24, with the code of commit `0c3e8d8`. One limit: the old README named details of five of them (q29, q33, q36, q38 and q39), and it was read before this work began. No rule was made for them.
- **Hidden questions** ([`eval/questions_hidden.jsonl`](../eval/questions_hidden.jsonl)): 36 more questions. An AI assistant wrote them in everyday words, and the same assistant checked the answers against the PDFs; no engineer has reviewed them. The rules were made without seeing them. 28 have an answer; 8 do not, and 6 of these 8 are near misses. They were scored once with the code of commit `06e52ba`, before any fix. A reviewer did this from a converted copy of the file; running the same code again gave the same rows.

| Rule | Value |
|---|---|
| Weight of a word in the sentence itself | 1.00 |
| Weight of a word in the lead-in | 0.80 |
| Weight of a word in the clause or chapter title | 0.60 |
| Weight of a word in the document title | 0.50 |
| Bonus for the clause that the search ranks first (half of it for the second, a third for the third, and so on) | 0.15 |
| Bonus for a sentence with a quantity, when the question does not show which kind it asks for | 0.10 |
| Clauses taken from the search | 8 |
| Smallest cover of an answer | 0.60 |
| Smallest cover when the search did not find the clause | 0.85 |
| Other clauses are shown when their score is this close to the best | 0.25 |
| Most clauses shown | 3 |
| A second item of the same list is added when it covers at least this much more of the question | 0.12 |

The smallest cover is the one rule with a clear trade-off. On the development questions, the best statement covers at least 0.701 of every question that has an answer. For the four questions without an answer it covers 0.166, 0.356, 0.521 and 0.830. The first limit lies between 0.521 and 0.701. The last of the four is turned away by the second limit, because the search did not find its clause.

## Results

A quote counts as right when both are true: its clause is one of the expected ones, and every expected value stands in the quoted sentence as a quantity with its unit. In documents without clause numbers the PDF page takes the place of the clause; the next page counts too, because an expected page names the page on which a passage starts. The intervals are exact 95% intervals (Clopper-Pearson).

| Measure | Development | Tuning | Test, first scoring | Test, after the fixes | Hidden, first scoring | Hidden, after the fixes |
|---|---|---|---|---|---|---|
| The first quote has the right value and the right clause | 19 of 20 (75% to 100%) | 57 of 67 (74% to 93%) | 11 of 20 (32% to 77%) | 11 of 20 (32% to 77%) | 6 of 28 (8% to 41%) | 6 of 28 (8% to 41%) |
| Right value and right clause among the first three quotes | 20 of 20 (83% to 100%) | 58 of 67 (76% to 94%) | 11 of 20 (32% to 77%) | 11 of 20 (32% to 77%) | 7 of 28 (11% to 45%) | 7 of 28 (11% to 45%) |
| The first quote is wrong | 1 of 20 (0% to 25%) | 2 of 67 (0% to 10%) | 5 of 20 (9% to 49%) | 5 of 20 (9% to 49%) | 2 of 28 (1% to 24%) | 1 of 28 (0% to 18%) |
| No clear match, although the documents have the answer | 0 of 20 (0% to 17%) | 8 of 67 (5% to 22%) | 4 of 20 (6% to 44%) | 4 of 20 (6% to 44%) | 20 of 28 (51% to 87%) | 21 of 28 (55% to 89%) |
| Of these, the right sentence is shown as unsure | 0 of 20 (0% to 17%) | 8 of 67 (5% to 22%) | not shown | 1 of 20 (0% to 25%) | not shown | 12 of 28 (24% to 63%) |
| The documents have no answer, and the tool gives none | 4 of 4 (40% to 100%) | 23 of 26 (70% to 98%) | 3 of 4 (19% to 99%) | 3 of 4 (19% to 99%) | 8 of 8 (63% to 100%) | 8 of 8 (63% to 100%) |
| The right value is marked in the first quote | 19 of 20 (75% to 100%) | 57 of 67 (74% to 93%) | 11 of 20 (32% to 77%) | 11 of 20 (32% to 77%) | 3 of 28 (2% to 28%) | 3 of 28 (2% to 28%) |
| The first quote is from a right clause or page, whatever its sentence says (counted later, from the saved results) | 19 of 20 (75% to 100%) | 57 of 67 (74% to 93%) | 14 of 20 (46% to 88%) | 14 of 20 (46% to 88%) | 6 of 28 (8% to 41%) | 6 of 28 (8% to 41%) |

The development and tuning columns show the code after the fixes; the counts before the fixes were the same. The two columns "after the fixes" are no independent test, because the misses were known by then. The scoring script of that version refused any further scoring of the test and the hidden questions. Their answers have been seen since, so they are development questions now.

Every passage that the tool showed was also compared with the PDF page that its link opens, with its list marker and its lead-in. A sentence may start there and run on to the next page. Found word for word: 43 of 43 (development), 184 of 184 (tuning), 52 of 52 (test), 96 of 96 (hidden).

What the numbers say:

- **Expect the hidden column.** The rules were shaped on the development and tuning questions, and most tuning questions were written with the answering sentence in view, so they share its words. The hidden questions are worded freely. Most of them get no clear answer.
- **The right sentence is often there, but the tool is not sure of it.** For 12 of the 28 hidden questions with an answer it now stands among the closest sentences: h01, h03, h05, h06, h14, h19, h20, h22, h23, h24, h25, h26. The first version of the page only said "Not found in these documents" and listed clause numbers. That was misleading, and it was the most important fault that the hidden questions showed.
- **The tool cannot tell a question that it misses from one that has no answer.** Both end in "No clear match", with closest sentences below it.
- **Finding the clause is easier than finding the sentence.** The search alone ranks a right clause or page first for 36 of the 40 old questions. The first quote comes from a right one for 33 of the 40. For 4 of them the tool finds no clear match, and for 3 it quotes another place.
- **Wrong first quotes among the test questions: q25, q28, q29, q33, q38.** Three of them (q25, q29, q38) come from the right clause or page, but from a sentence that does not hold every expected value. The other two come from another place. Read the clause, not only the quoted sentence. Among the hidden questions the first quote was wrong for h07, h25; after the fixes for h07.
- **No clear match among the test questions: q26, q34, q37, q39.** The question and the clause use different words, so too little of the question is covered.
- **Something quoted, although the documents have no answer: u07.** Asked how many parking lots must be reserved for charging electric vehicles, the page quotes a clause about emergency switches at charging stations. It names "reserved" and "new" as words that the quote does not contain.

The counts follow fixed rules, so a script can check them. Reading the answers showed where the rules and a reader would disagree, in both directions. The counts were not changed:

- q25 counts as wrong. The quote is from the right clause and holds the right size, but the program does not read "660-litre" as a quantity, because of the hyphen.
- q28 counts as wrong. The quote gives the right volume from an appendix that the answer key does not list.
- q29 counts as wrong. The question has two parts, and the quote answers only the first.
- q23 counts as right. The expected value stands in the quote, but the quote does not say how large the passing space must be, which was the second part of the question.
- h09 and h15 count as not shown. The right sentence is among the closest ones, but the answer key writes its values in a form that the program does not find in the sentence.

### What was fixed after the first scoring

Two reviewers tried the tool, and one of them scored the hidden questions. Each fault below was reproduced first. No rule was added for a single hidden question, and no limit was moved.

- The closest sentences are shown as unsure. Before, the page said "Not found".
- "Once a year", "twice a year" and "every month" were not read as an answer to "how often". A mere duration ("closes within 90 seconds") was. "The longest time" was read as a length.
- "Inspect", "check" and "examine" are now the same action. "Done" and "carried out" are not taken for an action.
- A paragraph after a list was counted to the last item of the list.
- One line of a checklist was taken for the title of chapter 10 of the Fire Code, and it stood above all its clauses.
- Titles and lines of contents pages were quoted as answers.
- In table rows, cells were marked that did not hold the kind of quantity asked for.
- Words that stand only in the heading, the lead-in or the document title were counted as if they stood in the quote.
- Questions with Chinese words were answered from the few English words in them. The page now asks for English.

### What if a rule had been chosen differently?

One rule at a time was changed, on the development and tuning questions only (`python eval/eval_quotes.py --sensitivity` at that commit). The columns count, for each of the two sets: first quote right, right among the first three, first quote wrong, no clear match although there is an answer, no answer given where there is none. The table was made again after the fixes.

| Rule changed | Chosen, tried | Development | Tuning |
|---|---|---|---|
| None | – | 19, 20, 1, 0, 4 | 57, 58, 2, 8, 23 |
| Smallest cover of an answer | 0.6, 0.5 | 19, 20, 1, 0, 3 | 60, 61, 2, 5, 21 |
| Smallest cover of an answer | 0.6, 0.55 | 19, 20, 1, 0, 4 | 57, 58, 2, 8, 22 |
| Smallest cover of an answer | 0.6, 0.65 | 19, 20, 1, 0, 4 | 54, 55, 2, 11, 23 |
| Smallest cover of an answer | 0.6, 0.7 | 19, 20, 1, 0, 4 | 48, 49, 2, 17, 23 |
| Smallest cover when the search did not find the clause | 0.85, 0.6 | 19, 20, 1, 0, 3 | 57, 58, 2, 8, 17 |
| Smallest cover when the search did not find the clause | 0.85, 0.75 | 19, 20, 1, 0, 3 | 57, 58, 2, 8, 22 |
| Smallest cover when the search did not find the clause | 0.85, 0.95 | 19, 20, 1, 0, 4 | 57, 58, 2, 8, 23 |
| Bonus for the clause that the search ranks first | 0.15, 0 | 18, 20, 2, 0, 4 | 54, 57, 4, 9, 23 |
| Bonus for the clause that the search ranks first | 0.15, 0.075 | 19, 20, 1, 0, 4 | 56, 58, 3, 8, 23 |
| Bonus for the clause that the search ranks first | 0.15, 0.3 | 18, 19, 2, 0, 4 | 56, 57, 2, 9, 22 |
| Bonus for a sentence with a quantity | 0.1, 0 | 19, 20, 1, 0, 4 | 57, 58, 2, 8, 23 |
| Bonus for a sentence with a quantity | 0.1, 0.2 | 19, 20, 1, 0, 4 | 57, 58, 2, 8, 23 |
| Distance to the best score | 0.25, 0.15 | 19, 19, 1, 0, 4 | 57, 58, 2, 8, 23 |
| Distance to the best score | 0.25, 0.35 | 19, 20, 1, 0, 4 | 57, 58, 2, 8, 23 |
| Second item of the same list | 0.12, 0.06 | 19, 20, 1, 0, 4 | 57, 58, 2, 8, 23 |
| Second item of the same list | 0.12, 0.24 | 18, 19, 2, 0, 4 | 57, 58, 2, 8, 23 |
| None, but with the name of the right document in front of every question | – | 19, 20, 1, 0, 4 | 57, 59, 2, 8, 23 |

### Without the search model

The page also works when the search model cannot be loaded. Search then uses keywords only. The columns are the same as above.

| Search | Development | Tuning |
|---|---|---|
| Hybrid, with the model | 19, 20, 1, 0, 4 | 57, 58, 2, 8, 23 |
| Keywords only | 19, 20, 1, 0, 4 | 55, 57, 3, 9, 21 |

## Limits

- The words of the question must meet the words of the code. A question in very different words often ends in "no clear match" or in a wrong quote.
- A question with two parts often gets a quote for one part only. Ask the parts one by one.
- A number that is joined to its unit by a hyphen ("660-litre") is only read as a quantity for units of time.
- A quote is one sentence, list item or table row. Conditions, exceptions and definitions can stand elsewhere in the clause or in another clause.
- Table cells with several lines are read line by line. Merged cells and headers with several rows are shown as printed, not interpreted. Such rows are often not found. An example is Table 2.2A of the Fire Code with the travel distances: "What is the maximum travel distance for offices?" gets a value from another clause. Drawings are not read.
- A paragraph that closes a list but is indented like its last item is counted to that item, for example the closing sentence of clause 4.3.1 of the engineers' guidelines.
- The clause numbers of four documents are not read: both Green Mark guides, the lift guide and the owner's guide of the structural inspection. They are cited by PDF page, although they print numbers of their own.
- The question sets are small and were written for this project. The intervals above show how much the counts can vary by chance alone; they do not cover the difference between these questions and yours.
