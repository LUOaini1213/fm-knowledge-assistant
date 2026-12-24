# Matching by meaning: plan and comparison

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

- **Text that stands for a statement:** (T1) the sentence alone; (T2) title of the clause, lead-in, sentence; (T3) title of the document, titles of the chapter and the clause, lead-in, sentence; (T4) the better of T2 and T3, with every cell of a table row written behind the header of its column.
- **Text that stands for the question:** the whole question; or the better of the whole question and its last sentence, because people first describe their case and then ask.
- **Ranking:** (R0) words only, as now; (R1) meaning only; (R2) rank fusion of meaning and words; (R3) a weighted sum of meaning, words, the kind of quantity asked for, and the rank of the clause in the present search.

All of them use bge-small-en-v1.5, the model that the project already has. Nothing is downloaded.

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
