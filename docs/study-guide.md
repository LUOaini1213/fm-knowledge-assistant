# Running the timing study: one page for the person in charge

中文版：[study-guide.zh.md](study-guide.zh.md)

**The question:** does the tool save time compared with the PDF files alone? **Who:** four or six people who can read
English building codes, never an odd number (see "Afterwards", 3). **How long:** 20 to 25 minutes each, one at a time, on this computer. If every question ran to the
four-minute limit, it would take about 50 minutes.

**Before the first person**

1. The ten questions are in `study/questions.json`, with the expected answers. Nobody who takes part may read that file.
   Run `python -m fmka.study check` ([format](../study/README.md)).
2. Start the page: `uvicorn fmka.api:app --port 8000`. Open <http://localhost:8000/study> and wait until it has loaded.
   The first start can take several minutes.
3. Do the trial run yourself ("Try the two practice questions"). Open one PDF and the search tool from it.
4. The trial uses the fictional code only. So open <http://localhost:8000> too. It must say "Searching 8 official
   documents". Ask one question and open its PDF.

**For each person**

1. Give the next code: P1, P2, P3 and so on. Never type a name. The order is fixed by the code:

   | Code | First half | Second half |
   |---|---|---|
   | P1, P5 | PDFs, questions A | tool, questions B |
   | P2, P6 | tool, questions A | PDFs, questions B |
   | P3 | PDFs, questions B | tool, questions A |
   | P4 | tool, questions B | PDFs, questions A |

2. Let the person read the text on the page and tick the box:

   > You will answer ten short questions about building codes: five with the PDF files only, and five with a search tool.
   > This takes about 20 to 25 minutes. This page saves your answers and the time for each question under a code such as
   > P1, not under your name. The data stays on this computer. Taking part is your choice. You can stop at any time without
   > a reason, and your answers are deleted if you ask. The tool is being tested, not you.

3. Say only this: "The clock starts when a question appears. You have four minutes. Type the value and the clause number.
   You may give up. In the PDF half you may use Ctrl+F in the PDF." Each half starts with a practice question.
4. Do not help, do not comment, and do not look at the screen all the time.
5. Before the second half and after each person, close all other tabs.

**If something goes wrong.** Every answer is saved at once. Open `/study` again and the session goes on where it stopped.
The clock of an open question keeps running, so do not restart the program while a question is open. If somebody stops and wants the answers removed, delete the file with their
code, for example `data/study/P3.jsonl`.

**Afterwards**

1. Run `python eval/analyse_study.py`. It lists answers that did not match, so that you can check the spelling by hand.
2. Read the line that starts with "How little this can prove" first. With four people the smallest possible p-value is
   0.125, so four people cannot reach the usual limit of 0.05, even if everybody is faster with the tool. With six people
   it is 0.031.
3. Why an even number: with four or six people, each set of questions is used equally often with the tool, and as many
   people start with the PDFs as with the tool. One set can be easier than the other, so with an odd number the result
   can lean to one side. If somebody drops out, add 4 to the code and give it to a new person: P2 becomes P6, P3 becomes P7.
   Codes that are four apart have the same order. If that code is taken, add 4 again. The analysis names the code to use.
4. What the study cannot show: the first sentence that the tool shows holds the answer for 10 of the 10 questions. With
   questions that it misses, people would lose time. This study does not measure that. Say so when you report the result.
5. Report all measures, also when the tool was not faster. Delete `data/study` when you no longer need it.
