"""Mutation check: compilable defects must cause real pytest test failures.

Run without arguments for the full clean baseline and mutation suite, or use --self-test
to check the harness in temporary toy projects without touching repository sources.
Collection/setup errors, missing reports, crashes and timeouts are infrastructure errors,
not mutation kills. Each subprocess gets a fresh bytecode location and every source write
is covered by restoration, including compilation and test-launch failures.
"""
import os
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = str(ROOT / "tests")
TEST_TIMEOUT_S = 300
MUTANTS = [
    ('src/fmka/answer.py', 'problems.append(f"numbers not found in the cited passages: {missing}")', 'pass'),
    ('src/fmka/answer.py', 'source_nums = set().union(*(numbers(passages[c - 1]) for c in good))',
     'source_nums = set().union(*(numbers(passages[c - 1]) for c in range(1, len(passages) + 1)))'),
    ('src/fmka/answer.py', 'bad = [c for c in cited if c < 1 or c > len(passages)]', 'bad = []'),
    ('src/fmka/answer.py', 'if top_sim is None or top_sim < min_sim:', 'if top_sim is None:'),
    ('src/fmka/answer.py', 'status = "answered" if not problems else "unverified"', 'status = "answered"'),
    ('src/fmka/answer.py', 'if not draft.upper().startswith("NOT_FOUND") and not CITE.search(draft):', 'if False:'),
    ('src/fmka/answer.py', 'if strict and not problems:', 'if False:'),
    ('src/fmka/extract.py', '("min", re.compile(MIN_WORDS + r"\\s*" + QTY, re.I)),', '("max", re.compile(MIN_WORDS + r"\\s*" + QTY, re.I)),'),
    ('src/fmka/extract.py', '("max", re.compile(r"\\bno\\b[^.;]{0,40}?\\bmore than\\s+" + QTY, re.I)),', ''),
    ('src/fmka/extract.py', 'out.append(Requirement("range", _num(lo), _unit(u2 or u1), subj, sentence, _num(hi)))', 'out.append(Requirement("range", _num(lo), _unit(u2 or u1), subj, sentence, None))'),
    ('src/fmka/extract.py', 'if MEASURE.search(subj) and len(subj.split()) <= 3 and len(parts) > 1:', 'if False:'),
    ('src/fmka/retrieval.py', 'self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}', 'self.idf = {t: 1.0 for t, f in df.items()}'),
    ('src/fmka/retrieval.py', 'agg[i] = agg.get(i, 0.0) + 1.0 / (k + rank + 1)', 'agg[i] = 1.0 / (k + rank + 1)'),
    ('src/fmka/retrieval.py', 'TOKEN = re.compile(r"[a-z]+|\\d+(?:\\.\\d+)*")', 'TOKEN = re.compile(r"[a-z0-9]+(?:\\.[0-9]+)*")'),
    ('src/fmka/parse.py', '(last_major is not None and major == last_major + 1 and starts_chapter)', '(last_major is not None)'),
    ('src/fmka/classify.py', 'return " ".join(CLAUSE_REF.sub(" ", text).split())', 'return " ".join(text.split())'),
    ('src/fmka/search.py', 'allowed = None if not docs else set(index.chunks.index[index.chunks.doc_id.isin(docs)])', 'allowed = None'),
    # Classification must not encode source/chapter metadata or train on held-out rows.
    ("src/fmka/classify.py", "index.model.encode(texts,",
     'index.model.encode([f"{index.titles[r.doc_id]} {r.heading} {r.text}" for r in ch.itertuples()],'),
    ("src/fmka/classify.py", "fit([texts[i] for i in tr], labels[tr])", "fit(texts, labels)"),
    ("src/fmka/classify.py", "fit(vectors[tr], labels[tr])", "fit(vectors, labels)"),
    # Candidate restrictions must apply before top-k selection in both retrieval branches.
    ("src/fmka/retrieval.py", "candidates = np.array([i for i in candidates if i in allowed_ids], dtype=int)",
     "candidates = np.arange(len(s))"),
    ("src/fmka/retrieval.py", "if allowed_ids is not None:\n            ids = sorted({int(i) for i in allowed_ids})",
     "if False:\n            ids = sorted({int(i) for i in allowed_ids})"),
    # Public interfaces withhold invalid drafts and return readable extractive evidence.
    ("src/fmka/api.py", 'a.text if a.status == "answered" else None',
     'a.text if a.status != "extractive" else None'),
    ("src/fmka/api.py", '"text": ix.row(c)["text"]', '"text": ""'),
    ("src/fmka/cli.py", 'text = "The generated answer failed validation and has been withheld." if a.status == "unverified" else a.text',
     "text = a.text"),
    # API responses keep their hardening headers.
    ("src/fmka/api.py", 'response.headers.setdefault("X-Content-Type-Options", "nosniff")', "pass"),
    ("src/fmka/api.py", 'response.headers.setdefault("Content-Security-Policy", _DOCS_CSP if docs else _JSON_CSP)',
     'response.headers.setdefault("Content-Security-Policy", _DOCS_CSP)'),
    # Numeric verification must include worded values, unsupported forms and signs.
    ("src/fmka/numeric.py", "for match in WORD_SPAN.finditer(text):", "for match in ():"),
    ("src/fmka/answer.py", 'problems.append(f"unsupported numeric expressions: {unsupported}")', "pass"),
    ("src/fmka/numeric.py", 'return ("-" if sign else "") + result', "return result"),
    # Failed rebuilds preserve the old database, while successful rebuilds publish the replacement.
    ("src/fmka/index.py", "staged = Path(tmp) / db.name",
     "staged = Path(tmp) / db.name; db.unlink(missing_ok=True)"),
    ("src/fmka/index.py", "os.replace(staged, db)", "if not db.exists(): os.replace(staged, db)"),
    # Quantity claims bind local citations, units, exact bounds and explicit subjects.
    ("src/fmka/answer.py", "problems.extend(verify_claims(draft, passages))", "pass"),
    ("src/fmka/claims.py", "ALIASES[unit[1].lower()]", '"any-unit"'),
    ("src/fmka/claims.py", 'comparator = operator.lastgroup if operator else "eq"', 'comparator = "eq"'),
    ("src/fmka/claims.py", "return (subject, tuple(quantities)), None", 'return (("any-subject",), tuple(quantities)), None'),
    ("src/fmka/claims.py", "for c in refs for piece in _clauses", "for c in range(1, len(passages) + 1) for piece in _clauses"),
    ("src/fmka/claims.py", "local_numbers = set().union(*(scan_numbers(passages[c - 1])[0] for c in refs))",
     "local_numbers = set().union(*(scan_numbers(p)[0] for p in passages))"),
    ("src/fmka/claims.py", "if not subject:", "if False:"),
    ("src/fmka/answer.py", "for n, claim in enumerate(claims(draft), 1):", "for n, claim in enumerate(claims(draft)[:1], 1):"),
    ("src/fmka/answer.py", 'return reply.upper() == "YES"', 'return reply.upper().startswith("YES")'),
    ("src/fmka/claims.py", "if any(c.isalpha() and not c.isascii() for c in text):", "if False:"),
    # Each citation group binds to one adjacent sentence, before or after it.
    ("src/fmka/claims.py", "sentences[0][1] = lead", "sentences = [[s, lead] for s, _ in sentences]"),
    ("src/fmka/claims.py", "lead = refs            # leading", "lead = ()            # leading"),
    ("src/fmka/claims.py", "if not at_boundary or (sentences and not sentences[-1][1]):", "if not at_boundary:"),
    ("src/fmka/claims.py", "if not at_boundary or (sentences and not sentences[-1][1]):",
     "if not at_boundary or sentences:"),
    ("src/fmka/claims.py", "emit(sentences, ())\n            lead = refs", "emit(sentences, refs)\n            lead = refs"),
    ("src/fmka/claims.py", 'at_boundary = not sentences or bool(re.search(r"[.!?;\\n]", tail))', "at_boundary = True"),
    ("src/fmka/claims.py", "if _has_content(s)]", "if s.strip()]"),
    ("src/fmka/claims.py", "draft = _citation_phrases(draft)", "pass"),
    ("src/fmka/claims.py", "return any(ch.isalnum() for ch in text) and not LIST_MARKER.fullmatch(text)",
     "return any(ch.isalnum() for ch in text)"),
    ("src/fmka/claims.py", 'draft = pattern.sub(lambda m: f"{m[1]}{m[2]}{m[3]} ", draft)',
     'draft = pattern.sub(lambda m: f"{m[1]}{m[2]} ", draft)'),
    # Statements: clause numbers in order, list places, table cells, the right page, and only printed words.
    ("src/fmka/statements.py", "if page_no <= skip_pages:", "if False:"),
    ("src/fmka/statements.py", "if not any(OLD_TEXT.search(r.text) for r in rows)", "if True"),
    ("src/fmka/statements.py", "if _follows(number, last) or titled:", "if True:"),
    ("src/fmka/statements.py", "for i in range(1, len(parts) + 1)]", "for i in range(2, len(parts) + 1)]"),
    ("src/fmka/statements.py", "else v == value + 1 and not", "else v > value + 1 and not"),
    ("src/fmka/statements.py", "return sum(1 for level in levels if level[2] <= x + 3), *first[-1]", "return len(levels), *first[-1]"),
    ("src/fmka/statements.py", '> 1.2 * height and not number_or_marker:', "> 12 * height and not number_or_marker:"),
    ("src/fmka/statements.py", "            line += kept", "            line += 1"),
    ("src/fmka/statements.py", "[p for at, p in starts if at <= a][-1])", "starts[0][1])"),
    ("src/fmka/statements.py", "return all(part in found or", "return all(True or"),
    ("src/fmka/statements.py", 'if min(row.x1, ln["x1"]) > max(row.x0, ln["x0"])), None)', "if True), None)"),
    ("src/fmka/statements.py", "if number and number[0] in titles and", "if False and"),
    ("src/fmka/statements.py", 'text += "" if broken or not text else " "', 'text += "" if not text else " "'),
    ("src/fmka/statements.py", "if NOTE.fullmatch(cells[0]):", "if False:"),
    ("src/fmka/statements.py", "if not (bare(r) in running and", "if not (False and"),
    # Where a list item ends, what is a chapter, and which markers and lead-ins are printed.
    ("src/fmka/statements.py", "elif ends_item(item, cells):", "elif False:"),
    ("src/fmka/statements.py", "return not is_title(first) and not goes_on", "return not goes_on"),
    ("src/fmka/statements.py", "return not is_title(first) and not goes_on", "return not is_title(first)"),
    ("src/fmka/statements.py", 'later.cells[0].isdigit() and int(later.cells[0]) > number:', "False:"),
    ("src/fmka/statements.py", 'return (number, row.cells[1]) if m[1].split(".")[0] == str(number) else None', "return number, row.cells[1]"),
    ("src/fmka/statements.py", " and not contents(rows)", ""),
    ("src/fmka/statements.py", "return bool(mark) and _squeeze", "return True or _squeeze"),
    ("src/fmka/statements.py", 'or mark_is_printed(mark, words, full) else f"{mark} …"', 'or True else f"{mark} …"'),
    ("src/fmka/statements.py", "             if all(cell in plain or cell in full or", "             if all(True or"),
    ("src/fmka/statements.py", "if i and CONTINUES.match(text) else []", "if False else []"),
    ("src/fmka/parse.py", "            cur.line_to = n", "            cur.line_to = n + 40"),
    # Quantities: the asked kind, not the given one; the words that qualify a number; cells with another unit.
    ("src/fmka/quantity.py", 'rest = _GIVEN.sub(" ", question)', "rest = question"),
    ("src/fmka/quantity.py", "spans.append((start - len(before[0]) if before else start, end))", "spans.append((start, end))"),
    ("src/fmka/quantity.py", " and not find_quantities(cell, MEASURED):", ":"),
    ("src/fmka/quantity.py", "if numbers and not set(numbers) & set(given):", "if numbers:"),
    # How often, how long, what a term means, and which table cell holds the answer.
    ("src/fmka/quantity.py", '    "frequency": _FREQUENCY,', '    "frequency": _FREQUENCY.replace("once|twice", "never"),'),
    ("src/fmka/quantity.py", 'if "frequency" in kinds and _REPEATED.search(text):', 'if "frequency" in kinds:'),
    ("src/fmka/quantity.py", 'if "frequency" in kinds and _REPEATED.search(text):', "if False:"),
    ("src/fmka/quantity.py", 'r"(?:long|short)est(?! (?:\\w+ )?(?:time|period|duration|interval|wait)\\b))\\b", "length"),', 'r"(?:long|short)est)\\b", "length"),'),
    ("src/fmka/quantity.py", "return set() if asked_meaning(question) else", "return"),
    ("src/fmka/quantity.py", 'if not m or (m["d"] and asked_parts(question)):', "if not m:"),
    ("src/fmka/quantity.py", 'named = _kinds_in_header(column) or ({"count"} if "count" in kinds else set())', "named = kinds"),
    ("src/fmka/quantity.py", "if len(columns) != len(cells):", "if False:"),
    ("src/fmka/quantity.py", 'if i and not named and kinds - {"frequency", "slope", "money", "standard"}:', "if i and not named:"),
    ("src/fmka/quantity.py", "(marked if i else first).extend(", "marked.extend("),
    ("src/fmka/quantity.py", 'if len(unknown) == 1 and _kinds_in_header(" ".join(header)) & kinds:', "if False:"),
    # Drawn tables: cells of several lines, headers of several rows, open columns, tables that go on, text outside the cells.
    ("src/fmka/tables.py", "key=lambda p: (round(_middle(p)), p[\"x0\"])", "key=lambda p: -p[\"y0\"]"),
    ("src/fmka/tables.py", "if len(parts) < 2 or \" \".join", "if True or \" \".join"),
    ("src/fmka/tables.py", "values = [c for c in own if len(own) > 1 and all(_VALUE.match(p[\"text\"]) for p in c.pieces)]", "values = []"),
    ("src/fmka/tables.py", "values = [c for c in own if len(own) > 1 and all(_VALUE.match(p[\"text\"]) for p in c.pieces)]", "values = own"),
    ("src/fmka/tables.py", "if len(reached) > 1 and all(parts) and", "if False and"),
    ("src/fmka/tables.py", "    if any(map(_VALUE.match, [label, *values])):\n        return first\n", ""),
    ("src/fmka/tables.py", "if not (any(below[0] is a for a in above) or divided or all(", "if not (divided or all("),
    ("src/fmka/tables.py", "goes_on = bool(before) and _same_columns(before[0], columns) and (", "goes_on = bool(before) and ("),
    ("src/fmka/tables.py", "goes_on = bool(before) and _same_columns(before[0], columns) and (", "goes_on = False and ("),
    ("src/fmka/tables.py", "group = filled[0].text if len(filled[0].text) < 100 else \"\"", "group = \"\""),
    ("src/fmka/tables.py", "if len(several) < 2 or len(several) < 0.5 * len(bands):", "if len(several) < 2:"),
    ("src/fmka/tables.py", "return [p for p in pieces if p[\"line\"] is not None and p[\"line\"] not in used]", "return []"),
    ("src/fmka/statements.py", "        if sum(map(bool, labels.values())) < 0.5 * len(labels):", "        if True:"),
    ("src/fmka/statements.py", ' and table["body"] and not row.goes_on:', ' and table["body"]:'),
    ("src/fmka/statements.py", "        before = None  # only the first table", "        pass  # only the first table"),
    ("src/fmka/statements.py", "        if row.header is not None:  # a number in a drawn table", "        if False:  # a number in a drawn table"),
    # Titles in guides without clause numbers, questions as titles, annexes with sections of their own.
    ("src/fmka/statements.py", "strong = row.bold or row.size > 1.05 * body", "strong = row.size > 0"),
    ("src/fmka/statements.py", "> 2  # \"Q1\" can also stand in a drawing", ">= 0  # \"Q1\" can also stand in a drawing"),
    ("src/fmka/statements.py", "        elif wraps == \"question\" and not ANSWER.match(row.text):", "        elif False:"),
    ("src/fmka/statements.py", "wraps = (row.size, number) if len(m[2]) > 40 else None", "wraps = None"),
    ("src/fmka/statements.py", "row.page != sections[-1][0].page or row.section is not sections[-1][0].section or", "row.page != sections[-1][0].page or"),
    ("src/fmka/statements.py", "            elif annex_name and row.bold:", "            elif annex_name:"),
    ("src/fmka/statements.py", "            elif annex_name and row.bold:", "            elif False:"),
    ("src/fmka/statements.py", "if m := ANNEX.match(unlabelled.pop(str(row.page), \"\")):", "if m := ANNEX.match(\"\"):"),
    ("src/fmka/statements.py", "colon = [t for t in texts[-4:] if INTRODUCES.search(t)][-1:]", "colon = [t for t in texts[-4:] if t.endswith(\":\")][-1:]"),
    # Meaning: the three signals, the lead over other documents, places that are as good, the text behind a vector.
    ("src/fmka/meaning.py", "np.where(table.usable, cosine + WORDS * words, -np.inf)", "np.where(table.usable, cosine, -np.inf)"),
    ("src/fmka/meaning.py", "np.where(table.usable, cosine + WORDS * words, -np.inf)", "np.where(table.usable, WORDS * words, -np.inf)"),
    ("src/fmka/meaning.py", "np.where(table.usable, cosine + WORDS * words, -np.inf)", "cosine + WORDS * words"),
    ("src/fmka/meaning.py", "score = base[pool] + KIND * np.array([has_kind(i) for i in pool], dtype=float)", "score = base[pool]"),
    ("src/fmka/meaning.py", "self.meaning[0] + LEAD * self.lead", "self.meaning[0]"),
    ("src/fmka/meaning.py", "POOL if doc in (docs or ()) else OF_EACH", "0"),
    ("src/fmka/meaning.py", "if docs else np.ones(len(pool), dtype=bool)", "if False else np.ones(len(pool), dtype=bool)"),
    ("src/fmka/meaning.py", "score[i] - score[j] <= CLOSE and table.rows", "False and table.rows"),
    ("src/fmka/meaning.py", "score[i] - score[j] <= CLOSE and table.rows", "True and table.rows"),
    ("src/fmka/meaning.py", "            used.update(parts)\n", ""),
    ("src/fmka/meaning.py", "        if len(columns) == len(cells):", "        if False:"),
    ("src/fmka/meaning.py", "    if titles and lead.startswith(titles[-1]):", "    if False:"),
    ("src/fmka/meaning.py", "part for part in (title, *titles, lead[-300:], body) if part", "part for part in (title, lead[-300:], body) if part"),
    ("src/fmka/index.py", "order by position", "order by position desc"),
    ("src/fmka/index.py", "where table_name = 'statement_vectors'\").fetchall():", "\").fetchall():"),
    ("src/fmka/quantity.py", "return given | ({\"count\"} if _PEOPLE.search(question) else set())", "return set()"),
    ("src/fmka/quantity.py", "|(?=\\sper\\s)\"", "\""),
    ("src/fmka/quantity.py", "(?:x(?=[^A-Za-z]*\\d)[^A-Za-z]*)?", ""),
    ("src/fmka/quote.py", "wanted = kinds or (set() if term else given_kinds(question))", "wanted = kinds"),
    ("src/fmka/quote.py", "    if not scores.matched.any():\n        return result\n", ""),
    ("src/fmka/quote.py", "sure = ranking.confidence >= meaning.SURE and (", "sure = True and ("),
    ("src/fmka/quote.py", "scores.weight_in[action][i] > 0 and answer_spans(table.rows[i], wanted, given) is not None for i", "answer_spans(table.rows[i], wanted, given) is not None for i"),
    ("src/fmka/quote.py", "scores.weight_in[action][i] > 0 and answer_spans(table.rows[i], wanted, given) is not None for i", "scores.weight_in[action][i] > 0 for i"),
    ("src/fmka/quote.py", "if max(best.values()) - max(best[i] for i in parts) <= meaning.CLOSE\n", "if parts is found[0]\n"),
    ("src/fmka/quote.py", "if max(best.values()) - max(best[i] for i in parts) <= meaning.CLOSE\n", "if True\n"),
    ("src/fmka/quote.py", 'q["other_words"] = by_meaning and q["cover"] < MIN_COVER', 'q["other_words"] = by_meaning'),
    ("src/fmka/quote.py", 'q["other_words"] = by_meaning and q["cover"] < MIN_COVER', 'q["other_words"] = False'),
    ("src/fmka/quote.py", 's["kind"] in ("header", "label")', 's["kind"] in ("label",)'),
    ("src/fmka/quote.py", 's["kind"] in ("header", "label")', 's["kind"] in ("header",)'),
    ("src/fmka/statements.py", 'add("row" if table["caption"] or re.search(r"\\d", joined) else "label",', 'add("row",'),
    ("src/fmka/statements.py", 'add("row" if table["caption"] or re.search', 'add("row" if re.search'),
    ("src/fmka/quote.py", ' or s["text"].endswith("?"):', ":"),
    ("src/fmka/quote.py", 'if s["kind"] == "sentence" and own in s["heading"]:', "if False:"),
    ("src/fmka/quote.py", 'own = re.sub(r"^[\\d.]+\\s", "", s["text"])', 'own = s["text"]'),
    ("src/fmka/statements.py", "(PART.match(row.text) or", "(False or"),
    ("src/fmka/statements.py", " and not CAPTION.match(row.text)", ""),
    ("src/fmka/statements.py", "row.size > 1.05 * chapter_size and", "False and"),
    ("src/fmka/statements.py", " and plain(row) not in often", ""),
    ("src/fmka/statements.py", "section, wraps, last[True] = [row.text], None, (0,)", "section, wraps = [row.text], None"),
    ("src/fmka/quote.py", 'section = number[1] if number and not s["clause"] else ""', 'section = ""'),
    ("src/fmka/quote.py", 'if len(word) > 3 and word[-1] == "e":', 'if len(word) > 4 and word[-1] == "e":'),
    ("src/fmka/quote.py", 'if mode == "hybrid" and index.statement_vectors is not None:', "if index.statement_vectors is not None:"),
    # Quotes by words: what counts as a match, when to show several, and when to show nothing.
    ("src/fmka/quote.py", "(MIN_COVER if scores.searched[top] else SURE_COVER)", "MIN_COVER"),
    ("src/fmka/quote.py", "(MIN_COVER if scores.searched[top] else SURE_COVER)", "0"),
    ("src/fmka/quote.py", "ranked = best_statements(lambda i: answer_spans(table.rows[i], kinds, given) is not None", "ranked = best_statements(lambda i: True"),
    ("src/fmka/quote.py", "if scores.score[top] - scores.score[best] <= CLOSE:", "if True:"),
    ("src/fmka/quote.py", "if scores.score[top] - scores.score[best] <= CLOSE:", "if best == top:"),
    ("src/fmka/quote.py", "key=lambda found: -scores.score[found[0]])[:MAX_QUOTES]", "key=lambda found: -scores.score[found[0]])"),
    ("src/fmka/quote.py", "if sum(scores.rarity[t] for t in new) >= SECOND_PART * total:", "if False:"),
    ("src/fmka/quote.py", "if sum(scores.rarity[t] for t in new) >= SECOND_PART * total:", "if True:"),
    ("src/fmka/quote.py", "and (action is None or scores.weight_in[action][i] > 0))", ")"),
    # No clear match: sentences shown as unsure, warnings that compare with the sentence itself, honest markers.
    ("src/fmka/quote.py", "for t in missing if t not in around],", "for t in missing if False],"),
    ("src/fmka/quote.py", "missing if any(scores.weight_in[t][i] for i in parts)]", "missing if scores.weight_in[t].any()]"),
    ("src/fmka/quote.py", 'scores.weight_in[t][i] >= WEIGHTS["text"] for i in parts)', "scores.weight_in[t][i] > 0 for i in parts)"),
    ("src/fmka/quote.py", "if (t not in MEASURE or t in NAMED_MEASURE) and not in_sentence(t)", "if t not in MEASURE and not in_sentence(t)"),
    ("src/fmka/quote.py", "if all(answer_spans(rows[i], part, given) is None for i in parts)]", "if False]"),
    ("src/fmka/quote.py", 'return {**result, "status": "unsure", "message": UNSURE} if ranked else result', "return result"),
    ("src/fmka/quote.py", "        ranked += [(found[0], found[:1]) for found in best_statements(lambda i: True)", "        ranked += [(found[0], found[:1]) for found in []"),
    ("src/fmka/quote.py", 's["mark"] if s["mark_printed"] or not s["mark"] else', 's["mark"] if True else'),
    ("src/fmka/quote.py", '"mark": s["mark"] if s["mark_printed"] else "",', '"mark": s["mark"],'),
    ("src/fmka/quote.py", "if not is_english_text(question):", "if False:"),
    ("src/fmka/quote.py", "scores.score += table.defines(set(scores.written))", "pass"),
    ("src/fmka/quote.py", "named <= title | agencies[doc]]", "named & title]"),
    ("src/fmka/quote.py", "            return docs, m[2]", "            return docs, question"),
    ("src/fmka/quote.py", 'if INTRODUCES.search(s["text"]) and not number or re.match(r"(?:Figure|Diagram|Photo) \\d", s["text"]):', "if False:"),
    ("src/fmka/quote.py", '(bool(title) and s["text"].startswith(title))', "False"),
    ("src/fmka/quote.py", 'in introducing and not find_quantities(s["text"], MEASURED)))', "in introducing))"),
    ("src/fmka/quote.py", 'or ((s["doc_id"], s["clause"], s["text"]) in introducing and', "or (False and"),
    ("src/fmka/quote.py", 's["mark"] and s["lead"] == first["lead"]', 's["mark"]'),
    ("src/fmka/quote.py", 'text = _HOW.sub(" ", text.lower().replace(",", ""))', 'text = text.lower().replace(",", "")'),
    ("src/fmka/quote.py", "if low <= float(t) <= high]] = WEIGHTS[\"text\"]", "if False]] = WEIGHTS[\"text\"]"),
    ("src/fmka/quote.py", 'if not s["printed"] or s["kind"]', 'if s["kind"]'),
    ("src/fmka/quote.py", "if clause[0].isdigit() and not path[0].isdigit() else", "if True else"),
    ("src/fmka/quote.py", "self.rarity = {t: math.log(1 + n / (1 + c)) for t, c in count.items()}", "self.rarity = {t: 1.0 for t in count}"),
    ("src/fmka/quote.py", "scores.score += QUANTITY_BONUS * table.has_quantity", "pass"),
    ("src/fmka/quote.py", "bonus[same] = np.maximum(bonus[same], SEARCH_BONUS / rank)", "pass"),
    ("src/fmka/quote.py", "for t, weight in best.items() if weight or t not in MEASURE)", "for t, weight in best.items())"),
    ("src/fmka/quote.py", "out |= self.abbreviations.get(w.lower(),", "_ = self.abbreviations.get(w.lower(),"),
    ("src/fmka/quote.py", "allowed = allowed & sum((table.of_document[doc] for doc in docs if doc in table.of_document), np.zeros_like(allowed))", "pass"),
    # Pages: a section or a question as the place, the clause opened by a key, the note about other words.
    ("src/fmka/web/app.js", "  if (!q.clause_ref && q.section) return", "  if (false) return"),
    ("src/fmka/web/app.js", 'q.other_words ? t("by_meaning") : ""', '""'),
    ("src/fmka/web/app.js", "    first.open = !first.open;", "    first.open = false;"),
    ("src/fmka/web/app.js", '  $("#status").focus();', ""),
    # Pages: the fictional code never falls back to the official one, only known PDFs are served, nothing comes from outside.
    ("src/fmka/api.py", 'if name == "demo":', 'if name == "none":'),
    ("src/fmka/api.py", "if source is None or not _pdf(corpus_name, source).is_file():", "if False:"),
    ("src/fmka/api.py", 'for q in result["quotes"] + result["closest"]:', 'for q in result["quotes"]:'),
    ("src/fmka/api.py", "#page={q['page']}", "#page={q['page'] + 1}"),
    ("src/fmka/cli.py", "    except IOException as exc:", "    except ZeroDivisionError as exc:"),
    ("src/fmka/web/app.js", "if (mine !== latest) return;", ""),
    ("src/fmka/web/app.js", "latest += 1;  // an answer from", "// an answer from"),
    ("src/fmka/web/app.js", "closest.map((q) => card(q, false))", "[]"),
    ("src/fmka/web/app.js", "  if (inStudy) {", "  if (false) {"),
    ("src/fmka/web/study.js", "&& draft.participant === state.participant", ""),
    ("src/fmka/web/study.js", 'target: "study-tool"', 'target: "_blank"'),
    ("src/fmka/web/study.js", "  const nodes = lastOutcome();", "  const nodes = [];"),
    ("src/fmka/api.py", "_PAGE_CSP = (\"default-src 'none'; script-src 'self';", "_PAGE_CSP = (\"default-src *; script-src *;"),
    # Timing study: balanced order, the server's clock, one answer per question, no answer key in the page.
    ("src/fmka/study.py", '(("tool", "A"), ("pdf", "B")),', '(("pdf", "A"), ("tool", "B")),'),
    ("src/fmka/study.py", "ORDERS[(int(m[1]) - 1) % len(ORDERS) if m else 0]", "ORDERS[0]"),
    ("src/fmka/study.py", "if seconds >= CAP_SECONDS:", "if False:"),
    ("src/fmka/study.py", 'if not shown or shown["question"] != question_id:', "if not shown:"),
    ("src/fmka/study.py", "            os.fsync(f.fileno())", "            pass"),
    ("src/fmka/study.py", '{k: step["question"][k] for k in ("id", "question_en", "question_zh")}', 'step["question"]'),
    ("src/fmka/study.py", 'if done and done[-1]["practice"] and not shown:', "if done and not shown:"),
    ("src/fmka/study.py", 'if self.events and self.events[0].get("questions") != fingerprint(steps):', "if False:"),
    ("src/fmka/study.py", 'if k != "accepted_values"}', "}"),
    ("src/fmka/study.py", 'f.write("\\n" * cut_off + ', "f.write("),
    ("src/fmka/study.py", "            broken += 1", "            pass"),
    ("src/fmka/study.py", '"elapsed": round(self.clock() - shown["t"], 1)}', '"elapsed": 0}'),
    ("src/fmka/study.py", 'out["last"] = done[-1]["outcome"]', 'out["last"] = "answered"'),
    ("src/fmka/study.py", 'return page == question["pdf_page"] and question["document"] in cited_by_page()', 'return page == question["pdf_page"]'),
    ("src/fmka/study.py", 'return page == question["pdf_page"] and question["document"] in cited_by_page()', "return False"),
    ("src/fmka/study.py", 'or (by_page and page is None and number == str(question["pdf_page"]))', ""),
    ("src/fmka/study.py", "        text = words.sub(short, text)", "        pass"),
    ("src/fmka/study.py", 'elif plain_value(str(r["expected_value"])) not in [plain_value(v) for v in accepted]:', "elif False:"),
    ("src/fmka/study.py", "return number == right_number or", "return right_number.startswith(number) or"),
    # Analysis: giving up is not fast, the test is two-sided, only finished people and real questions count.
    ("eval/analyse_study.py", '"seconds": event["seconds"] if answered else study.CAP_SECONDS,', '"seconds": event["seconds"],'),
    ("eval/analyse_study.py", "as_far = sum(abs(sum(s * d", "as_far = sum((sum(s * d"),
    ("eval/analyse_study.py", "if len(a) == len(questions)}", "if a}"),
    ("eval/analyse_study.py", 'if event["event"] != "answer" or event["practice"]:', 'if event["event"] != "answer":'),
    ("eval/analyse_study.py", '"faster_with_tool": sum(d > 0 for d in differences)', '"faster_with_tool": sum(d >= 0 for d in differences)'),
    ("eval/analyse_study.py", 'a["seconds"] if a["right"] else study.CAP_SECONDS)', 'a["seconds"])'),
    ("eval/analyse_study.py", "    if other:", "    if False:"),
    ("eval/analyse_study.py", 'if side(second["mean_difference"]) != side(time["mean_difference"]) else ""', 'if False else ""'),
    ("eval/analyse_study.py", "'the tool' if first['pdf'] > first['tool'] else 'the PDFs'", "'the PDFs'"),
    # Scorer of the quotes: exact intervals, values with their unit, whole clause numbers, test questions once.
    ("eval/eval_quotes.py", "tail = (1 - level) / 2", "tail = 1 - level"),
    ("eval/eval_quotes.py", "wanted = {v for v in wanted if v[1]} or wanted", 'wanted = {(n, "") for n, _ in wanted}'),
    ("eval/eval_quotes.py", 'shown.startswith((place + ".", place + ","))', "shown.startswith(place)"),
    ("eval/check_statements.py", "for clause, place in printed - places)", "for clause, place in set())"),
    ("eval/check_readme.py", "            if got != want:", "            if False:"),
    ("eval/check_readme.py", "for p in phrases if p not in flat]", "for p in phrases if False]"),
    ("eval/eval_quotes.py", "    if FINAL.exists():", "    if False:"),
    ("eval/eval_quotes.py", 'if (commit() or "-dirty").endswith("-dirty"):', "if False:"),
    ("eval/eval_quotes.py", 'if seen & {q["q"] for q in load_questions(None, path)[0]}:', "if False:"),
    ("eval/eval_quotes.py", '"only_among_closest": lambda r: any(r["closest_right"]),', '"only_among_closest": lambda r: bool(r["closest_right"]),'),
    ("eval/eval_quotes.py", '"first_clause_right": lambda r: bool(r["right"]) and r["first_clause_right"],', '"first_clause_right": lambda r: r["first_clause_right"],'),
    ("eval/eval_quotes.py", 'best_match = [r for r in rows if r["status"] == "found"]', 'best_match = [r for r in answerable if r["status"] == "found"]'),
    ("eval/eval_quotes.py", '"top_sentence_right": lambda r: (r["right"] + r["closest_right"])[:1] == [True],', '"top_sentence_right": lambda r: r["right"][:1] == [True],'),
    ("eval/eval_quotes.py", 'if " " in expected and len(re.findall(r"\\d+", expected)) > 1 and not marked_only', 'if False and not marked_only'),
    ("eval/eval_quotes.py", 'for p in question.get("also_right", [])]', "for p in []]"),
    ("eval/eval_quotes.py", "            if words not in here and words not in run_on:", "            if False:"),
    ("eval/eval_quotes.py", """if s["mark"] and not s["mark"].endswith("…") and re.sub""", """if False and re.sub"""),
    ("eval/eval_quotes.py", 'return all(re.sub(r"\\s", "", cell) in before', "return all(True"),
    ("eval/eval_quotes.py", "clause[0] if clause and numbered[document] or not page else", "clause[0] if clause or not page else"),
    ("eval/eval_quotes.py", "in (0, 1) if page else", "in (-1, 0, 1) if page else"),
    ("eval/analyse_study.py", 'if sets["A"] == sets["B"] else', "if True else"),
    ("eval/analyse_study.py", 'if n % 2 else "")', 'if False else "")'),
    ("eval/check_statements.py", "if shown.get(n) != {plain(title)}),", "if n not in shown),"),
    # Found by a reviewer: the lead over the other documents, the instruction of the search model, the order of a header.
    ("src/fmka/meaning.py", 'others = ~table.of_document[table.rows[pool[order[0]]]["doc_id"]][pool]', "others = np.arange(len(pool)) != order[0]"),
    ("src/fmka/index.py", "self.model.encode([QUERY_PREFIX + q]", "self.model.encode([q]"),
    ("src/fmka/tables.py", "HEADER_JOIN.join(h.text for h in above[id(c)] + [c])", "HEADER_JOIN.join(h.text for h in [c] + above[id(c)])"),
    # Drawn tables: coloured backgrounds, values that are words, a first row that names the columns, the rest of a cell.
    ("src/fmka/tables.py", "            if len(stack) > 1:", "            if False:"),
    ("src/fmka/tables.py", "|(?:Yes|No)[*†^]*$", ""),
    ("src/fmka/tables.py", "if crosses and a[1::2]", "if a[1::2]"),
    ("src/fmka/tables.py", "if crosses and a[1::2]", "if False and a[1::2]"),
    ("src/fmka/tables.py", "if len(values) > 3 and", "if False and"),
    ("src/fmka/tables.py", "if len(values) > 3 and", "if len(values) > 1 and"),
    ("src/fmka/tables.py", "rest = goes_on and filled[0].x0 > columns[0] + _SLIVER", "rest = False"),
    ("src/fmka/statements.py", '"row" if len(cells) > 1 else "label", " | ".join(cells), row.page,', '"row", " | ".join(cells), row.page,'),
    # Lists: notes that interrupt them, numbers that start again, (i) after (h), advice, dashes, tables of a chapter, examples.
    ("src/fmka/statements.py", "            closed = levels[:]\n", ""),
    ("src/fmka/statements.py", "if style == first[-1][0] and abs(left - x) < 4:", "if False:"),
    ("src/fmka/statements.py", "inside = len(readings) > 1 and x > left + 8", "inside = False"),
    ("src/fmka/statements.py", "return sum(1 for level in levels if level[2] < x - 3), *readings[0]", "return len(levels), *readings[0]"),
    ("src/fmka/statements.py", "        elif ADVICE.match(row.text):", "        elif False:"),
    ("src/fmka/statements.py", '            lead.insert(0, ["", item.title])', "            pass"),
    ("src/fmka/statements.py", '|[-–](?= [A-Z“\\"])', ""),
    ("src/fmka/statements.py", "            if CHAPTER_TABLE.match(text):", "            if False:"),
    ("src/fmka/statements.py", '"" if clause.isdigit() else clause,', "clause,"),
    ("src/fmka/statements.py", '            example, section = "", row.section', "            section = row.section"),
    ("src/fmka/statements.py", '                lead.insert(0, ["", section[0].example])', "                pass"),
    ("src/fmka/statements.py", '"caption": above if EXAMPLE.match(above) else ""', '"caption": ""'),
    ("eval/check_statements.py", "letter(x) and roman(y) or roman(x) and letter(y)", "False"),
    # Quotes: amounts are no intervals, plural measures, active questions, advice and examples, what stands beside a quote.
    ("src/fmka/quantity.py", "daily|hourly)\\b{_NO_AMOUNT})", "daily|hourly)\\b)"),
    ("src/fmka/quantity.py", "diameter|circle|dimension|offset|setback)s?|", "diameter|circle|dimension|offset|setback)|"),
    ("src/fmka/quote.py", 'm["passive"] or m["done"] or m["active"]', 'm["passive"] or m["done"] or ""'),
    ("src/fmka/quote.py", 'm["passive"] or m["done"] or m["active"]', 'm["passive"] or m["active"] or ""'),
    ("src/fmka/quote.py", '             and standing(table.rows[parts[0]]) != "example"]', "             ]"),
    ("src/fmka/quote.py", 'is not None and standing(table.rows[i]) != "example"', "is not None"),
    ("src/fmka/quote.py", '"advice" if any(map(ADVICE.match, titles)) else', '"advice" if False else'),
    ("src/fmka/quote.py", 'standing(s) == (None if stands == "advice" else stands)]', "True]"),
    ("src/fmka/quote.py", "before = [] if stands == \"advice\" else [n - 1 for n in wanted if n]", "before = []"),
    ("src/fmka/quote.py", 'else ("doc_id", "clause", "table", "path")', 'else ("doc_id", "clause", "table")'),
    ("src/fmka/quote.py", "               and scores.written[t] not in NOT_NAMED]", "               ]"),
    ("src/fmka/quote.py", '    clause += "".join(f", {mark}" for mark in more', '    clause += "".join("" for mark in more'),
    ("src/fmka/web/app.js", 'if (first) first.scrollIntoView({ block: "center" });', ""),
    ("src/fmka/web/app.js", "    if (details.children.length < 2) await fill();", "    if (details.children.length > 1) return;\n    await fill();"),
    ("src/fmka/web/app.js", 'q.standing ? element("p", { class: "check" }, t(q.standing)) : null', "null"),
    ("src/fmka/web/app.js", 'words.replaceAll(" › ", ": ")', "words"),
    # The study names the code that evens out the groups; another version is judged with the values of each place.
    ("eval/analyse_study.py", "free = next(n for n in range(lacking + 1, 100, 4) if n not in taken)", "free = max(taken) + 1"),
    ("eval/analyse_study.py", "lacking = one if count[one] < count[other] else other", "lacking = one"),
    ("eval/eval_quotes.py", "(place[2:] or [question[\"expect\"]])[0]", 'question["expect"]'),
    ("eval/eval_quotes.py", 'quotation["sentences"] + quotation.get("beside", [])', 'quotation["sentences"]'),
    ("eval/eval_quotes.py", 'env={**os.environ, "PYTHONPATH": str(Path(folder).resolve() / "src")}', "env=None"),
    ("eval/check_readme.py", "2 * sum(comb(better + worse, k)", "sum(comb(better + worse, k)"),
    ("eval/check_readme.py", "worse = sum(y and not x for x, y in pairs), sum(x and not y for x, y in pairs)", "worse = sum(y and not x for x, y in pairs), 0"),
    ("eval/check_readme.py", 'assert after["rules"]["meaning"] == scored["rules"]["meaning"] == rules,', "assert True,"),
    ("eval/check_readme.py", 'assert frozen["final"] == scored["counts"],', "assert True,"),
]
# The tests most likely to catch a defect run first; the whole suite still decides whether a mutant survives.
FIRST = {"src/fmka/tables.py": "test_tables.py", "src/fmka/meaning.py": "test_meaning.py",
         "src/fmka/statements.py": "test_statements.py", "src/fmka/parse.py": "test_statements.py",
         "src/fmka/quantity.py": "test_quantity.py", "src/fmka/quote.py": "test_quote.py", "src/fmka/study.py": "test_study.py",
         "eval/analyse_study.py": "test_study_analysis.py", "eval/eval_quotes.py": "test_eval_quotes.py",
         "eval/check_statements.py": "test_statements.py", "eval/check_readme.py": "test_readme_numbers.py",
         "src/fmka/api.py": "test_pages.py", "src/fmka/claims.py": "test_claim_verification.py",
         "src/fmka/answer.py": "test_core.py", "src/fmka/extract.py": "test_core.py", "src/fmka/retrieval.py": "test_core.py",
         "src/fmka/numeric.py": "test_numeric_verification.py", "src/fmka/classify.py": "test_classification_features.py",
         "src/fmka/index.py": "test_index_publication.py", "src/fmka/search.py": "test_filtered_search.py",
         "src/fmka/cli.py": "test_quote.py", "src/fmka/web/app.js": "test_pages.py", "src/fmka/web/study.js": "test_pages.py"}

class HarnessError(RuntimeError):
    """The run supplies no valid evidence about a mutant."""


def replacement(root, mutant):
    fname, old, new = mutant
    path = root / fname
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    # LF-authored anchors also work in Windows CRLF checkouts; restoration still uses raw bytes.
    newline = "\r\n" if "\r\n" in text else "\n"
    old = old.replace("\r\n", "\n").replace("\n", newline)
    new = new.replace("\r\n", "\n").replace("\n", newline)
    if text.count(old) != 1 or old == new:
        raise HarnessError(f"mutation target must occur once and change: {fname}: {old[:70]}")
    return path, raw, text.replace(old, new).encode("utf-8")


def compile_source(raw, path):
    # Compile without importing the module or creating a .pyc next to product sources.
    if path.suffix == ".js":  # a page script; only whole, valid statements are changed in the list above
        return
    try:
        compile(raw, str(path), "exec")
    except (SyntaxError, ValueError) as exc:
        raise HarnessError(f"mutant does not compile; not a kill: {path}: {exc}") from exc


def run_tests(root, tests, output_dir, *, fail_fast=False, timeout=TEST_TIMEOUT_S, first=None):
    output_dir.mkdir(parents=True)
    report = output_dir / "pytest.xml"
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)  # always run the declared suite, not a shell's -k filter
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(root / "src"), str(root), env.get("PYTHONPATH")]))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPYCACHEPREFIX"] = str(output_dir / "pycache")
    cmd = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
           f"--junitxml={report}", *([str(Path(tests) / first)] if first else []), str(tests)]
    if fail_fast:
        cmd.append("-x")
    try:
        result = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise HarnessError(f"pytest timed out after {timeout}s; not a kill") from exc
    except OSError as exc:
        raise HarnessError(f"pytest could not start; not a kill: {exc}") from exc
    output = result.stdout + result.stderr
    (output_dir / "pytest.log").write_text(output, encoding="utf-8")
    try:
        document = ET.parse(report)
    except (OSError, ET.ParseError) as exc:
        raise HarnessError(f"pytest exited {result.returncode} without a valid report; not a kill:\n"
                           + output[-3000:]) from exc
    cases = document.findall(".//testcase")
    errors = document.findall(".//error")
    skipped = sum(case.find("skipped") is not None for case in cases)
    failures = []
    for case in cases:
        failure = case.find("failure")
        if failure is not None:
            name = f"{case.get('classname', '')}::{case.get('name', '')}"
            message = " ".join((failure.get("message") or failure.text or "test failure").split())
            failures.append(f"{name}: {message[:180]}")
    if errors or not cases or len(cases) == skipped or result.returncode not in (0, 1):
        raise HarnessError(f"pytest exited {result.returncode}, {len(errors)} errors, "
                           f"{len(cases)} cases/{skipped} skipped; not a kill:\n" + output[-3000:])
    if (result.returncode == 1) != bool(failures):
        raise HarnessError(f"pytest exit/report disagree; not a kill:\n" + output[-3000:])
    return {"killed": bool(failures), "tests": len(cases), "skipped": skipped, "failures": failures}


def run_mutant(root, tests, mutant, output_dir, *, timeout=TEST_TIMEOUT_S, first=None):
    path, raw, changed = replacement(root, mutant)
    try:
        path.write_bytes(changed)
        compile_source(path.read_bytes(), path)
        return run_tests(root, tests, output_dir, fail_fast=True, timeout=timeout, first=first)
    finally:
        path.write_bytes(raw)
        if path.read_bytes() != raw:
            raise HarnessError(f"source restoration failed: {path}")


def main():
    # Check every anchor and the syntax of every proposed mutant before any source write.
    originals = {}
    for mutant in MUTANTS:
        path, raw, changed = replacement(ROOT, mutant)
        originals[path] = raw
        compile_source(changed, path)
    started = time.monotonic()
    escaped = 0
    try:
        with tempfile.TemporaryDirectory(prefix="fmka-mutation-") as scratch:
            output_dir = Path(scratch)
            base = run_tests(ROOT, TESTS, output_dir / "baseline")
            if base["killed"]:
                raise HarnessError("unmodified tests fail; fix the baseline first:\n" + "\n".join(base["failures"]))
            print(f"baseline: {base['tests']} cases, {base['skipped']} skipped, "
                  f"{time.monotonic() - started:.1f}s", flush=True)
            for i, mutant in enumerate(MUTANTS, 1):
                result = run_mutant(ROOT, TESTS, mutant, output_dir / f"mutant-{i:03d}", first=FIRST.get(mutant[0]))
                escaped += not result["killed"]
                evidence = result["failures"][0] if result["killed"] else "no test failed"
                anchor = " ".join(mutant[1].split())[:70]
                print(f"{'killed ' if result['killed'] else 'ESCAPED'} [{i}/{len(MUTANTS)}] "
                      f"{mutant[0]}: {anchor} -- {evidence}", flush=True)
                if not result["killed"]:
                    raise HarnessError(f"mutant {i}/{len(MUTANTS)} escaped; stopped for review after restoring source")
    finally:
        unexpected = [path for path, raw in originals.items() if not path.exists() or path.read_bytes() != raw]
        for path in unexpected:
            path.write_bytes(originals[path])
        if unexpected:
            raise HarnessError("unexpected source changes restored: " + ", ".join(map(str, unexpected)))
    print(f"{len(MUTANTS) - escaped}/{len(MUTANTS)} mutants killed "
          f"({time.monotonic() - started:.1f}s); all source bytes restored", flush=True)
    return 1 if escaped else 0


def self_test():
    """Exercise failure classification/restoration without importing product code."""
    import py_compile
    import unittest
    from unittest.mock import patch

    class HarnessTests(unittest.TestCase):
        def setUp(self):
            self.scratch = tempfile.TemporaryDirectory(prefix="fmka-harness-test-")
            self.addCleanup(self.scratch.cleanup)
            self.root = Path(self.scratch.name)
            self.source = self.root / "subject.py"
            self.original = b"VALUE = 1\n"
            self.source.write_bytes(self.original)
            self.tests = self.root / "test_subject.py"
            self.tests.write_text("from subject import VALUE\ndef test_value():\n    assert VALUE == 1\n")

        def mutate(self, new, **kwargs):
            try:
                return run_mutant(self.root, self.tests, ("subject.py", "VALUE = 1", new),
                                  self.root / "run", **kwargs)
            finally:
                self.assertEqual(self.source.read_bytes(), self.original)

        def test_assertion_failure_ignores_stale_bytecode(self):
            py_compile.compile(str(self.source), doraise=True,
                               invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
            result = self.mutate("VALUE = 2")
            self.assertTrue(result["killed"])
            self.assertIn("test_value", result["failures"][0])

        def test_multiline_anchor_preserves_windows_line_endings(self):
            raw = b"VALUE = 1\r\nUNUSED = 0\r\n"
            self.source.write_bytes(raw)
            path, original, changed = replacement(self.root,
                ("subject.py", "VALUE = 1\nUNUSED = 0", "VALUE = 2\nUNUSED = 0"))
            self.assertEqual(original, raw)
            self.assertEqual(changed, b"VALUE = 2\r\nUNUSED = 0\r\n")
            self.assertEqual(path.read_bytes(), raw)

        def test_survivor_is_not_a_kill(self):
            self.assertFalse(self.mutate("VALUE = 1 # unchanged behavior")["killed"])

        def test_compile_failure_restores_source(self):
            with self.assertRaisesRegex(HarnessError, "does not compile"):
                self.mutate("VALUE = (")

        def test_collection_failure_is_not_a_kill(self):
            with self.assertRaisesRegex(HarnessError, "not a kill"):
                self.mutate("raise ImportError('synthetic collection failure')")

        def test_setup_failure_is_not_a_kill(self):
            self.tests.write_text("import pytest\n@pytest.fixture(autouse=True)\n"
                                  "def broken():\n    raise RuntimeError('synthetic fixture failure')\n"
                                  "def test_value():\n    assert False\n")
            with self.assertRaisesRegex(HarnessError, "not a kill"):
                self.mutate("VALUE = 2")

        def test_timeout_is_not_a_kill_and_restores_source(self):
            with self.assertRaisesRegex(HarnessError, "timed out"):
                self.mutate("import time; time.sleep(10); VALUE = 1", timeout=1)

        def test_launch_failure_is_not_a_kill_and_restores_source(self):
            with patch.object(subprocess, "run", side_effect=OSError("synthetic launch failure")):
                with self.assertRaisesRegex(HarnessError, "could not start; not a kill"):
                    self.mutate("VALUE = 2")

        def test_crash_without_report_is_not_a_kill(self):
            with self.assertRaisesRegex(HarnessError, "without a valid report; not a kill"):
                self.mutate("import os; os._exit(3)")

        def test_all_skipped_is_not_a_kill(self):
            self.tests.write_text("import pytest\n@pytest.mark.skip(reason='synthetic skip')\n"
                                  "def test_value():\n    assert False\n")
            with self.assertRaisesRegex(HarnessError, "not a kill"):
                self.mutate("VALUE = 2")

        def test_exit_and_failure_report_must_agree(self):
            def fake_run(*args, **kwargs):
                (self.root / "run" / "pytest.xml").write_text(
                    '<testsuites><testsuite><testcase name="fake">'
                    '<failure message="synthetic"/></testcase></testsuite></testsuites>')
                return subprocess.CompletedProcess(args[0], 0, stdout="", stderr="")

            with patch.object(subprocess, "run", side_effect=fake_run):
                with self.assertRaisesRegex(HarnessError, "exit/report disagree; not a kill"):
                    self.mutate("VALUE = 2")

    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(HarnessTests))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # a console that cannot show one sign must not stop the check
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    if sys.argv[1:]:
        sys.exit("usage: python tests/mutate.py [--self-test]")
    try:
        sys.exit(main())
    except HarnessError as exc:
        sys.exit(f"MUTATION ERROR: {exc}")
