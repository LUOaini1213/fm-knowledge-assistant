"""Which kind of quantity a question asks for, and where such quantities stand in a sentence.

"How wide ...?" asks for a length, so "not less than 850mm" can answer it and "at least 2 hours" cannot. The words
before a number that change its meaning ("not less than", "every") are part of the quantity.
"""
import re

_NUMBER = r"\d+(?:,\d{3})*(?:\.\d+)?"
_DIGITS = rf"(?<![\w.:/])(?:{_NUMBER}(?:(?:\s?[-–+]\s?|\s(?:and|or|to)\s){_NUMBER})?|[½¼¾])"  # also "460 to 480"
_WORDS = r"\b(?:half an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_TIME = r"(?:hours?|hrs?|h|minutes?|mins?|seconds?|secs?|years?|yearly|months?|weeks?|days?)\b"
# "Table 4", "Cl.4.2", "Class 1" and "SS 578" are names, not quantities.
_NOT_A_NAME = "".join(rf"(?<!{w})" for w in ("Table ", "Figure ", "Diagram ", "Class ", "Chapter ", "Part ", "lause ", "lauses ",
                                             "Section ", r"[Cc]l\.", r"[Cc]l\. ", "[A-Z] "))
UNITS = {
    "length": _DIGITS + r"\s?(?:mm|cm|km|m|millimet(?:re|er)s?|met(?:re|er)s?)\b(?!/)",
    "area": _DIGITS + r"\s?(?:m2|m²|sq ?m|square met(?:re|er)s?)\b",
    "volume": _DIGITS + r"\s?(?:m3|m³|L|litres?|cubic met(?:re|er)s?)\b(?!/)",
    "time": rf"{_DIGITS}\s?-?\s?{_TIME}|{_WORDS}[ -]{_TIME}|\b(?:annually|yearly|monthly|weekly|daily)\b",
    "percent": _DIGITS + r"\s?(?:%|per ?cent\b)",
    "temperature": _DIGITS + r"\s?[°º]\s?C\b",
    "pressure": _DIGITS + r"\s?(?:kPa|MPa|Pa|bar|psi|kN/m2|kN/m²)\b",
    "flow": _DIGITS + r"\s?(?:[Ll]/min|[Ll]/s|L/d|m3/h|m³/h|cmh)\b",
    "light": _DIGITS + r"\s?(?:lux|lx)\b",
    "sound": _DIGITS + r"\s?dB(?:A\b|\(A\)|\b)",
    "force": _DIGITS + r"\s?(?:kg|kN|N|tonnes?)\b(?!/)",
    "speed": _DIGITS + r"\s?m/s\b",
    "power": _DIGITS + r"\s?(?:kWh|MWh|kW|W)\b",
    "money": r"\$\s?" + r"\d[\d,.]*",
    "slope": r"\b1\s?:\s?\d+(?:\.\d+)?\b|\b1 in \d+\b|" + _DIGITS + r"\s?(?:[°º](?!\s?C)|degrees\b)",
    # a bare number in front of a noun: "25 persons", "two exits"
    "count": _NOT_A_NAME + rf"{_DIGITS}(?:\s(?:persons?|people|occupants?|storeys?|points?)\b"
               rf"|(?=\s(?!{_TIME}|(?:and|or|of|to|for|in|at|by|as|per|metres?)\b)[a-z]{{3,}}))|{_WORDS}\b(?![ -]{_TIME})",
    "number": _NOT_A_NAME + r"(?<![\w.:/])\d+\.\d+(?!\.?\w|\s?[:/%°º²³]|\s(?:mm|cm|m|km|kg|sq)\b)",  # a ratio or factor: "1.45"
    "standard": r"\b(?:SS|BS|EN|ISO|IEC|ASTM|NFPA|UL|AS|CP)(?:\s(?:EN|ISO|IEC|CP))*\s?[A-Z]?\d[\w.:-]*\w",
}
UNITS = {kind: re.compile(pattern) for kind, pattern in UNITS.items()}
MEASURED = set(UNITS) - {"count", "number", "standard"}  # a number with a unit

_BEFORE = re.compile(
    r"(?:(?:(?:not|no|nor) )?(?:be )?(?:less|more|greater|higher|lower|further|longer|wider|narrower|deeper|taller|steeper|faster|earlier|later|older) than"
    r"|(?:not )?exceed(?:s|ing)?|at least|at most|up to|(?:a )?(?:minimum|maximum)(?: of)?|min\.?|max\.?|within|once every|every"
    r"|between|above|below|[≥≤><±]=?)\s*$", re.I)

ASKS = [(re.compile(pattern, re.I), set(kinds.split())) for pattern, kinds in (
    (r"\bhow (?:often|soon|quickly|frequently)|\bhow many (?:years|months|weeks|days|hours|minutes)|\b(?:frequency|duration|"
     r"validity|valid)\b|\bfire[- ](?:resist|rat)|resistance rating", "time"),
    (r"\bhow long\b|\b(?:interval|period|length)\b", "time length"),
    (r"\bhow (?:wide|high|tall|deep|far|thick|close|near)|\b(?:width|height|depth|distance|clearance|headroom|thickness|"
     r"spacing|gap|radius|diameter|circle|dimensions?|offset|setback|apart|(?:wid|high|tall|deep|long|short|thick)est)\b", "length"),
    (r"\bhow (?:large|big)|\bhow much (?:floor |clear )?(?:space|area|room)|"
     r"\b(?:what|which|minimum|maximum) (?:\w+ ){0,5}(?:area|size|space)\b", "area length percent"),
    (r"\b(?:percentage|per ?cent|proportion|share|fraction)\b|\bhow much of\b|\bby how much\b", "percent"),
    (r"\bhow many (?!years|months|weeks|days|hours|minutes)|\bnumber of\b|\boccupant load\b", "count"),
    (r"\btemperature|\bhow (?:warm|hot|cold)", "temperature"),
    (r"\bpressure", "pressure"), (r"\bflow", "flow"), (r"\billuminance|\blux\b|\bhow bright|\blighting level", "light"),
    (r"\bhow loud|\bnoise|\bsound level", "sound"), (r"\b(?:gradient|slope|steep(?:est)?)\b", "slope"),
    (r"\bvolume\b|\bhow much water", "volume"), (r"\bforce\b|\bhow (?:heavy|strong)|(?<!occupant )\bload\b|\bweight", "force pressure"),
    (r"\bspeed\b|\bhow fast", "speed"), (r"\bpower\b|\benergy use", "power"),
    (r"\b(?:cost|price|fee|fine|penalty)\b", "money percent"), (r"\b(?:factor|ratio|coefficient)\b", "number percent slope power"),
    (r"\b(?:which|what)(?: \w+)? standards?\b", "standard"))]
_SOME_LIMIT = re.compile(r"\b(?:minimum|maximum|least|most|lowest|highest|smallest|largest|shortest|longest|limit|how much)\b", re.I)
_GIVEN = re.compile(r"\w+ (?:(?:of|is|to|at|over|above|exceeding|more than|up to|a) )*(?:"
                    + "|".join(UNITS[k].pattern for k in sorted(MEASURED)) + ")")


def asked_kinds(question):
    """Kinds of quantity that can answer the question; empty when it does not ask for one.

    A quantity that the question gives itself ("a ramp with a gradient of 1:12") is not what it asks for.
    """
    rest = _GIVEN.sub(" ", question)
    kinds = set().union(*(k for pattern, k in ASKS if pattern.search(rest)))
    return kinds or (MEASURED if _SOME_LIMIT.search(rest) else set())


def find_quantities(text, kinds):
    """[(start, end)] of the quantities of the given kinds, each with the words that qualify it."""
    spans = []
    for start, end in sorted(m.span() for kind in kinds for m in UNITS[kind].finditer(text)):
        if spans and start < spans[-1][1]:
            spans[-1] = (spans[-1][0], max(end, spans[-1][1]))
            continue
        before = _BEFORE.search(text[spans[-1][1] if spans else 0:start])
        spans.append((start - len(before[0]) if before else start, end))
    return spans


def find_cells(row, kinds, given=()):
    """[(start, end)] of the cells of a table row that can hold the answer: numbers to the right of the row's label.

    given: numbers from the question; the cell "1:12" is what was asked about, not the answer. In a cell with running
    text only the quantity is marked.
    """
    short, typed, at = [], [], 0
    for i, cell in enumerate(row.split(" | ")):
        numbers = re.findall(r"\d+(?:[.:]\d+)*", cell.replace(",", ""))
        if i and numbers and not set(numbers) & set(given):
            spans = find_quantities(cell, kinds & MEASURED)
            if kinds and not spans and find_quantities(cell, MEASURED):
                pass  # "6 h" cannot answer "how deep" or "how many"
            elif len(cell.split()) <= 5:
                short.append((at, at + len(cell)))
                spans = spans and [(0, len(cell))]
            typed += [(at + a, at + b) for a, b in spans]
        at += len(cell) + 3
    return typed or short
