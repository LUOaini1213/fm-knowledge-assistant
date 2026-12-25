# Matching by meaning: plan and comparison

**In short.** On the development questions, comparing meanings, with a smaller weight for shared words and for the kind of quantity, puts the right sentence first for clearly more questions than words alone. At least 8 of 10 "best matches" should be right. The comparison just kept this aim; the final questions, which were scored once afterwards, missed it: 11 of 16. There the tool was sure and right more often than the first version, but it is not proven that the first place got better. All results of that scoring are in [quoted-answers.md](quoted-answers.md).

The numbers on this page belong to the program as it was before the final scoring (commit `24cf03b`). Faults in the reading of the documents were fixed later. No weight and no limit was changed.

The first version of the quoted answers asked that a statement repeats at least 60% of the words of the question. Questions in everyday words fail that rule: of 28 such questions the first quote was right for 6, and 21 ended in "no clear match". This page plans, compares and reports a second way: compare the meaning of the question with the meaning of every statement.

## Plan, written on 2026-12-25 before the comparison

### Question sets

| Set | With an answer | Without | Words | Used before? |
|---|---|---|---|---|
| Development (`questions.jsonl`, q01 to q20, u01 to u04) | 20 | 4 | close to the codes | yes, rules were made on it |
| Tuning (`questions_tuning.jsonl`) | 67 | 26 | close to the codes | yes, rules were made on it |
| Test (`questions.jsonl`, q21 to q40, u05 to u08) | 20 | 4 | close to the codes | answers seen, so now a development set |
| Old hidden (`questions_hidden.jsonl`) | 28 | 8 | everyday | answers seen, so now a development set |
| Second development (`questions_dev2.jsonl`) | 45 | 15 | everyday | new; written by an AI assistant for this step, not checked by an engineer |

An AI assistant wrote all of these questions. A further set is kept apart. The builder has not seen it, and a reviewer scores it once, on one named commit.

### What decides

The aim is a tool for questions in everyday words. So every share below is taken twice, over the 73 everyday questions (old hidden, second development) and over the 107 older ones (development, tuning, test), and the two shares are averaged. Everyday words count for half in this way, and no set can win by its size.

1. **Ranking.** The deciding measure is the share of questions whose first statement is right (right clause and every expected value), whether or not the tool would be sure enough to show it. Ties are broken by the share with a right statement among the first three clauses, then by the share with the right clause first.
2. **Cross-validation.** One set is left out at a time. The numbers of a candidate (its weights) are chosen on the other four sets, and the fifth is scored with them. The five results are put together. This estimate decides between candidates, not the best fit on all sets.
3. **Simple wins.** A candidate with more numbers is taken only if this estimate is at least 2 percentage points better than that of the simpler one.

### Candidates

- **Text that stands for a statement:** the sentence alone; title of the clause, lead-in and sentence; title of the document, titles of the chapter and the clause, lead-in and sentence; the better of the last two, with every cell of a table row written behind the header of its column.
- **Text that stands for the question:** the whole question; or the better of the whole question and its last sentence, because people first describe their case and then ask.
- **Ranking:** words only, as now; meaning only; rank fusion of meaning and words (only the two ranks count, not the scores); a weighted sum of meaning, words, the kind of quantity asked for, and the rank of the clause in the present search.

All of them use bge-small-en-v1.5, the model that the project already has. Nothing is downloaded. (Short labels such as "T4" in this plan were later replaced by the names.)

### When the tool is sure

Three states: "best match" (one clause), "several fit" (two or three clauses), "unsure" (the closest sentences, marked as such). The limits are chosen with these aims, in this order:

- (a) at least 8 of 10 answers shown as "best match" have the right clause and the right value;
- (b) at most 1 of 5 questions without an answer gets "best match" or "several fit";
- (c) then as many right answers as possible: a right "best match", or a right clause and value among the "several".

(a) and (b) must hold on the everyday questions alone and on all questions together. Two ways are compared: limits on the best score and on its distance to the next clause; and one estimated chance of being right from a few signals (logistic regression). The limits are chosen on four sets and checked on the fifth, as above. If the cross-validated shares miss (a) or (b), the limits are chosen again with stricter aims on the four sets (85% and 15%, then 90% and 10%). If that is not enough, the page says so.

### A language model as chooser

Fixed before any trial: a small local model may choose among the best 10 to 15 statements and returns only a number or "none". It is kept, as a switch that is off by default, only if it raises "first quote right" by at least 8 percentage points over the rule above, does not raise wrong first quotes, and answers in under 8 seconds per question on this laptop.

### Rules made from mistakes

The misses are sorted by cause. A rule is added only if it helps a kind of question that several development questions show. After such changes the whole comparison is run again.

### The scorer

Before the comparison the scorer learns the form of the new question file: further places where the answer also stands count as right, a place such as "Appendix 2 (c), p35" is read as its clause, and an expected value in words or with several parts ("1200 x 1200") counts when it stands in the quoted sentence as printed. The old sets must keep their old counts.

## What was changed first: how the documents are read

The first comparison showed where the misses came from. Sorted by cause, over the everyday questions:

| Cause | Examples among the development questions | What was done |
|---|---|---|
| A table with several lines in a cell, or several header rows, fell apart | d206, d216, d222, d227, d239, d245, q15 | Tables drawn with lines are read cell by cell (`tables.py`) |
| A printed question was quoted instead of its answer, and the answer did not say what it was about | d238, d239, d240, d241, h28 | The question is the title of its answer and is never quoted |
| Sentences in the guides without clause numbers did not say what they were about | d227, d230, d242, d243 | The printed section titles are read and kept as the heading |
| The kind of quantity was not recognised ("how hard", "what fall", "how soon ... repeated", "20 air changes") | d214, d221, d230, d233 | The words were added to the kinds |
| The question gives a quantity and asks for none ("Does a 60 sq m room need ...?") | d201, d202, d220, d232 | A limit of the same kind gets the bonus |
| Word endings: "pipe" and "pipes" did not meet, nor other short words that end in e | found while writing a test | One rule corrected |
| The second appendix of the Fire Code was cited as the first | d212 | The title of this appendix stands only in the contents; it is named in `sources.json` |

One idea was tried and left out: a list of about 60 everyday phrases and the words that the codes use for them ("nappy" for "diaper"). It gained less than one percentage point, and it was written after the questions had been seen.

All this was done before the comparison below, and it helps both the old rules and the new ones. After it, the comparison was run again from the start, as planned.

## Results of the comparison

Shares in percent, on the questions that were left out when the numbers were chosen. "Mean" is the deciding measure: the mean of the everyday and the older questions.

| Ranking | Settings tried | First is right, mean | everyday | older | Right among the first three, mean | Right clause first, mean |
|---|---|---|---|---|---|---|
| Words only, the kind of quantity as a condition | 1 | 63 | 41 | 84 | 73 | 68 |
| Meaning only | 1 | 61 | 48 | 74 | 76 | 80 |
| Meaning and words | 7 | 67 | 52 | 81 | 80 | 83 |
| Rank fusion of meaning and words, with the kind | 15 | 72 | 63 | 80 | 83 | 85 |
| Weighted sum of meaning, words and kind; without the rule for given quantities | 35 | 77 | 67 | 88 | 85 | 86 |
| **Weighted sum of meaning, words and kind (chosen)** | 35 | 78 | 68 | 88 | 85 | 86 |
| The same; meaning of the sentence alone | 35 | 65 | 52 | 78 | 77 | 72 |
| The same; clause title, lead-in, sentence | 35 | 78 | 67 | 89 | 84 | 85 |
| The same; document, all titles, lead-in, sentence | 35 | 77 | 67 | 88 | 85 | 86 |
| The same; better of the whole question and its last sentence | 35 | 78 | 68 | 88 | 85 | 86 |

**Chosen:** the weighted sum with 0.4 for the words and 0.1 for the kind. The same two weights came out best on every four sets. Rank fusion is weaker here, because it throws away how much closer one statement is than the next. Meaning alone and words alone miss different questions; together they find clearly more. For the text of a statement the three longer candidates differ by one or two questions. The fullest one was taken, because its table rows can be understood on their own. The last sentence of a question adds nothing. The rank of the clause in the older search (part of the weighted sum in the plan) added nothing in a first run and was dropped, so the page no longer needs that search.

Items of one list that are nearly as good as the best one form one quote. How near?

| Close | First is right, mean | Right among the first three, mean | Statements in the first quote |
|---|---|---|---|
| 0.00 | 76 | 84 | 1.00 |
| 0.01 | 78 | 85 | 1.05 |
| **0.03** | 78 | 85 | 1.08 |
| 0.05 | 78 | 85 | 1.10 |
| 0.08 | 78 | 87 | 1.17 |

0.03 was taken: beyond it the quotes get longer and the first place does not get better. The same number decides when "several fit".

### When the tool is sure

Every row was chosen on four sets and scored on the fifth. The aim for the questions without an answer was "at most 20%".

| Confidence | Everyday: best match right, of | several with right, of | no answer in the documents but one given, of | All: best match right, of | several with right, of | no answer but one given, of | Right answers shown, mean % |
|---|---|---|---|---|---|---|---|
| Score | 14 of 17 | 4 of 6 | 1 of 23 | 94 of 106 | 23 of 37 | 15 of 57 | 59 |
| Score + twice the distance to the next clause | 22 of 25 | 4 of 6 | 1 of 23 | 102 of 118 | 22 of 33 | 16 of 57 | 64 |
| Score + the lead over the other documents | 20 of 22 | 6 of 7 | 1 of 23 | 99 of 111 | 25 of 35 | 13 of 57 | 64 |
| Score + twice the lead | 21 of 24 | 7 of 8 | 2 of 23 | 100 of 113 | 26 of 36 | 14 of 57 | 65 |
| Score + three times the lead | 21 of 24 | 7 of 8 | 1 of 23 | 100 of 112 | 26 of 36 | 12 of 57 | 65 |
| Meaning + the lead over the other documents | 23 of 28 | 8 of 9 | 4 of 23 | 98 of 110 | 26 of 34 | 11 of 57 | 65 |
| **Meaning + twice the lead** | 25 of 31 | 8 of 9 | 3 of 23 | 100 of 113 | 27 of 35 | 10 of 57 | 67 |
| Meaning + three times the lead | 25 of 31 | 8 of 9 | 3 of 23 | 101 of 115 | 27 of 36 | 12 of 57 | 67 |
| Meaning + four times the lead | 24 of 29 | 8 of 9 | 2 of 23 | 100 of 113 | 27 of 35 | 11 of 57 | 66 |
| Logistic regression on the score and both distances | 22 of 25 | 5 of 6 | 2 of 23 | 101 of 115 | 24 of 34 | 15 of 57 | 64 |

**Chosen:** the meaning of the best statement plus twice its lead over the best statement of any other document. Among the rows that keep both aims it shows the most right answers:

- (a) 25 of 31 everyday answers and 100 of 113 of all answers shown as "best match" were right. The aim was 80%.
- (b) 3 of 23 everyday questions without an answer and 10 of 57 of all of them got one. The aim was at most 20%.

The everyday share in (a) is only just above the aim, so it can come out below it on new questions. The limit chosen on all five sets is 0.966; 0.97 is used.

One step differs from the plan. At first aim (a) was also enforced inside every four sets. With one everyday set left out, only the other one remains, and a few wrong answers among its surest pushed the limit far up (from 1.1 to 1.9 for the triple lead). So the limit is set by aim (b) alone, and aim (a) is checked on the sets that were left out. It holds there.

By set, each scored with the limit from the other four:

| Left out | Best match right, of | several with right, of | no answer but one given, of |
|---|---|---|---|
| Development | 16 of 18 | 2 of 2 | 1 of 4 |
| Tuning | 47 of 48 | 13 of 18 | 4 of 26 |
| Test | 12 of 16 | 4 of 6 | 2 of 4 |
| Old hidden | 12 of 12 | 4 of 4 | 0 of 8 |
| Second development | 13 of 19 | 4 of 5 | 3 of 15 |

### What became of the aims

The final questions were scored once, on commit `afac50f`:

- (a) **Missed.** 11 of 16 answers shown as "best match" were right (95% interval 41% to 89%); the aim was at least 8 of 10. The cross-validated 25 of 31 on this page was too good, as the last section of this page expected.
- (b) **Met.** 1 of 15 questions without an answer got one; the aim was at most 1 of 5.

### The language model as chooser

Left out, and this was a judgement. qwen3.5:4b was asked once for each of the 237 development questions and got the ten best places. By the rule fixed in advance the chooser just qualifies: 10 points more right first quotes (73% against 63%), as many wrong ones (18 against 18), and 6.9 seconds per question on average. We left it out because it needs 3 to 4 GB of memory of its own, took more than 8 seconds for 26 of the 237 questions, and was much slower when other programs needed the memory. The model had been asked before the last corrections to the ranking. With enough memory, this is the next thing to try. The summary is in `eval/results/chooser.json`; the script and the single answers are in commit `afac50f`.

## What this does not show

- All five sets were seen while the reading of the documents was improved. Leaving one set out protects the weights and the limit, not the changes to the reading. So the numbers on this page are too good. The final questions were the test.
- The questions were written by an AI assistant and not checked by an engineer.
- 73 everyday questions are few. One question more or less moves a share by more than one percentage point.
- `python eval/compare_matching.py` repeats the comparison. It needs the index and the search model. With the present reading of the documents the numbers differ a little from this page.
