"""Two checks of statements.py on the official documents; the result file holds counts and clause numbers only.

1. Places inside a clause ("9.7.2a.(3)") against the cross-references that the codes print themselves. The Fire Code and
   the Accessibility Code often point to a part of a clause: "Cl.2.2.13b.(7)(c)", "clause 6.5.3(a)". If the lists of a
   clause are read rightly, every such part exists under the same name.
2. How many statements do not stand word for word in the plain text of their page. These are never quoted.

python eval/check_statements.py     needs the official PDFs; writes eval/results/statements.json
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fmka.statements import document_statements  # noqa: E402

PRINTED = {"firecode2023": re.compile(r"Cl\.\s?(\d+(?:\.\d+)+)([a-z]\.(?:\(\w{1,3}\)){0,4}|(?:\(\w{1,3}\)){1,4})"),
           "accessibility2025": re.compile(r"[Cc]lauses?\s(\d+(?:\.\d+)+)((?:\(\w{1,3}\)){1,3})")}


def compare(statements, pattern):
    """{references, found, missing}: distinct references to a part of a clause, and how many lead to such a part."""
    bare = lambda place: re.sub(r"[().\s]", "", place)
    places = {(s.clause, bare(s.path)) for s in statements if not s.table}
    printed = {(m[1], bare(m[2])) for s in statements for m in pattern.finditer(s.text)}
    missing = sorted(f"{clause} {place}" for clause, place in printed - places)
    return {"references": len(printed), "found": len(printed) - len(missing), "missing": missing}


def main():
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    statements = {s["id"]: document_statements(s, ROOT / "data" / "raw") for s in sources}
    result = {"places": {doc: compare(statements[doc], pattern) for doc, pattern in PRINTED.items()},
              "statements": {doc: {"read": len(rows), "never_quoted": sum(not s.printed for s in rows)}
                             for doc, rows in statements.items()}}
    out = ROOT / "eval" / "results" / "statements.json"
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
