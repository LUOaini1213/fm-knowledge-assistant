# The ten study questions

Put the questions in `study/questions.json`. The file is a list of ten objects. Every object has exactly these fields:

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

Capital letters, spaces and words such as "at least" in front of a value make no difference, so `accepted_values` only
needs real alternatives. A more exact clause number ("2.2.1a.") is right as well; a shorter one ("2.2") is wrong.

Check the file with `python -m fmka.study check`. It names every mistake. The page `/study` runs the same check and does
not start until the file is right.

Do not change the questions after the first person has started. The page notices it and refuses to mix two versions.

`src/fmka/demo_code/practice.json` is a small example in the same format. It holds the two practice questions, which are
about the fictional code.

`eval/analyse_study.py` writes `study/results.json` when people have taken part. That file does not exist yet, because
the study has not been run.
