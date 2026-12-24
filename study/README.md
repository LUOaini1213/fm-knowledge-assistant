# The ten study questions

**The study has not been run. No person has answered these questions yet, and there are no results.**

`questions.json` holds the ten questions of the timing study, with the expected answers. Nobody who takes part may read it
beforehand. An AI assistant wrote the questions and checked the answers against the official PDFs; no engineer has reviewed
them. The questions are in the project's own words and point to clause numbers and pages; they quote no document text.

**What the ten questions cannot show.** The first sentence that the tool shows holds the answer for 10 of the 10 questions
(`eval/results/quotes_study.json`; the questions were chosen before, not by this result). So the study measures the time when
the tool works. It says nothing about the time that is lost on a question that the tool misses.

The file is a list of ten objects. Every object has exactly these fields:

| Field | Meaning | Example |
|---|---|---|
| `id` | short name, different for every question | `"A1"` |
| `set` | `"A"` or `"B"`; five questions in each | `"A"` |
| `pair` | 1 to 5. A pair is one question from A and one from B that are about equally hard | `1` |
| `question_en`, `question_zh` | the question in English and in simple Chinese | |
| `expected_value` | the right value with its unit | `"950 mm"` |
| `accepted_values` | every spelling that counts as right, `expected_value` included | `["950 mm", "950", "0.95 m"]` |
| `clause` | the clause number, or `"p. 8"` in a document without clause numbers | `"2.2.1"` |
| `document` | the id from `sources.json` | `"firecode2023"` |
| `pdf_page` | page of the PDF file, counted from 1 | `35` |

What counts as right:

- **Value.** Capital letters, spaces, words such as "at least" in front of a value, and units written out ("3 metres" for
  "3 m") make no difference, so `accepted_values` only needs real alternatives.
- **Clause.** A more exact clause number ("2.2.1a.") is right as well; a shorter one ("2.2") is wrong.
- **Page instead of a clause.** The tool does not read the clause numbers of four documents (`"numbered": false` in
  `sources.json`) and shows the PDF page instead. For these documents the PDF page ("p. 141") counts as right too, in both
  halves of the study. Otherwise the tool's own answer would be marked wrong. In this file that concerns A3 and B3.
  This rule was fixed on 2026-12-25, before anyone took part.

Check the file with `python -m fmka.study check`. It names every mistake. The page `/study` runs the same check and does
not start until the file is right.

Do not change a question after the first person has started. The page does not let that person go on with another version,
and the analysis stops when somebody answered other questions than those in this file. A new spelling in `accepted_values`
may be added at any time.

`src/fmka/demo_code/practice.json` is a small example in the same format. It holds the two practice questions, which are
about the fictional code.

`eval/analyse_study.py` writes `study/results.json` when people have taken part. That file does not exist yet.
