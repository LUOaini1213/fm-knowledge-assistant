"""Which kind of quantity a question asks for, and where such quantities stand in a sentence.

"How wide ...?" asks for a length, so "not less than 850mm" can answer it and "at least 2 hours" cannot. The words
before a number that change its meaning ("not less than", "every") are part of the quantity.
"""
import re

_NUMBER = r"\d+(?:,\d{3})*(?:\.\d+)?"
_DIGITS = rf"(?<![\w.:/])(?:{_NUMBER}(?:(?:\s?[-–+]\s?|\s(?:and|or|to)\s){_NUMBER})?|[½¼¾])"  # also "460 to 480"
_WORDS = r"\b(?:half an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_TIME = r"(?:hours?|hrs?|h|minutes?|mins?|seconds?|secs?|years?|yearly|months?|monthly|weeks?|weekly|days?)\b"
_PERIOD = r"(?:hour|day|week|fortnight|month|quarter|year|annum)\b"
# A frequency without a number of its own: "once a year", "two times per month", "every week", "twice daily". It can answer
# "how often" but not "how many minutes". A duration ("every 2 weeks", "at intervals of 3 years") answers "how often" only in
# a sentence about something that is repeated; "closes within 90 seconds" does not.
# In front of a noun, "daily" says how large something is ("the total daily refuse output"), unless the noun is something
# that people do: "monthly maintenance", "a quarterly review", "at yearly intervals".
_NO_AMOUNT = (r"(?! (?!(?:and|or|to|at|by|for|in|on|if|as|with|unless|until|based|according|depending|basis|intervals?|\w+ing|inspections?|"
              r"examinations?|maintenance|reviews?|tests?|checks?|audits?|surveys?|drills?|visits?|servic\w+)\b)[a-z])")
_FREQUENCY = (rf"(?:\b(?:once|twice)|(?:{_WORDS}|(?<![\w.])\d+) times?)(?: (?:(?:in )?an?|per|each|every) {_PERIOD}"
              rf"| (?:daily|weekly|monthly|quarterly|annually|yearly)\b)|\b(?:every|each) {_PERIOD}"
              rf"|\b(?:annually\b|(?:yearly|half-yearly|quarterly|monthly|fortnightly|weekly|daily|hourly)\b{_NO_AMOUNT})")
# "Table 4", "Cl.4.2", "Class 1" and "SS 578" are names, not quantities.
_NOT_A_NAME = "".join(rf"(?<!{w})" for w in ("Table ", "Figure ", "Diagram ", "Class ", "Chapter ", "Part ", "lause ", "lauses ",
                                             "Section ", r"[Cc]l\.", r"[Cc]l\. ", "[A-Z] "))
UNITS = {
    "length": _DIGITS + r"\s?(?:mm|cm|km|m|millimet(?:re|er)s?|met(?:re|er)s?)\b(?!/)",
    "area": _DIGITS + r"\s?(?:m2|m²|sq ?m|square met(?:re|er)s?)\b",
    "volume": _DIGITS + r"\s?(?:m3|m³|L|litres?|cubic met(?:re|er)s?)\b(?!/)",
    "time": rf"{_DIGITS}\s?-?\s?{_TIME}|{_WORDS}[ -]{_TIME}",
    "frequency": _FREQUENCY,
    "percent": _DIGITS + r"\s?(?:%|per ?cent\b)",
    "temperature": _DIGITS + r"\s?[°º]\s?C\b",
    "pressure": _DIGITS + r"\s?(?:kPa|MPa|Pa|bar|psi|kN/m2|kN/m²)\b",
    "flow": _DIGITS + r"\s?(?:(?:[Ll]/min|[Ll]/s|L/d|m3/h|m³/h|cmh)\b|air changes?(?: (?:per|an) hour)?)",
    "light": _DIGITS + r"\s?(?:lux|lx)\b",
    "sound": _DIGITS + r"\s?dB(?:A\b|\(A\)|\b)",
    "force": _DIGITS + r"\s?(?:kg|kN|N|tonnes?)\b(?!/)",
    "speed": _DIGITS + r"\s?m/s\b",
    "power": _DIGITS + r"\s?(?:kWh|MWh|kW|W)\b",
    "money": r"\$\s?" + r"\d[\d,.]*",
    "slope": r"\b1\s?:\s?\d+(?:\.\d+)?\b|\b1 in \d+\b|" + _DIGITS + r"\s?(?:[°º](?!\s?C)|degrees\b)",
    # a bare number in front of a noun: "25 persons", "two exits"; or a rate: "200 per 100 sq m"
    "count": _NOT_A_NAME + rf"{_DIGITS}(?:\s(?:persons?|people|occupants?|storeys?|points?)\b|(?=\sper\s)"
               rf"|(?=\s(?!{_TIME}|(?:and|or|of|to|for|in|at|by|as|per|metres?)\b)[a-z]{{3,}}))|{_WORDS}\b(?![ -]{_TIME})",
    "number": _NOT_A_NAME + r"(?<![\w.:/])\d+\.\d+(?!\.?\w|\s?[:/%°º²³]|\s(?:mm|cm|m|km|kg|sq)\b)",  # a ratio or factor: "1.45"
    "standard": r"\b(?:SS|BS|EN|ISO|IEC|ASTM|NFPA|UL|AS|CP)(?:\s(?:EN|ISO|IEC|CP))*\s?[A-Z]?\d[\w.:-]*\w",
}
UNITS = {kind: re.compile(pattern) for kind, pattern in UNITS.items()}
_REPEATED = re.compile(r"\b(?:every|each|once|twice|times (?:an?|per|each|every)|intervals?|frequency|periodic(?:ally)?|(?:\d-|\b)(?:yearly|monthly|weekly))\b", re.I)
MEASURED = set(UNITS) - {"count", "number", "standard"}  # a number with a unit

_BEFORE = re.compile(
    r"(?:(?:(?:not|no|nor) )?(?:be )?(?:less|more|greater|higher|lower|further|longer|wider|narrower|deeper|taller|steeper|faster|earlier|later|older) than"
    r"|(?:not )?exceed(?:s|ing)?|at least|at most|up to|(?:a )?(?:minimum|maximum)(?: of)?|min\.?|max\.?|within|once every|every"
    r"|between|above|below|[≥≤><±]=?)\s*$", re.I)

ASKS = [(re.compile(pattern, re.I), set(kinds.split())) for pattern, kinds in (
    (r"\bhow (?:often|frequently)|\bhow many times\b|\bfrequenc(?:y|ies)\b", "frequency"),
    (r"\bhow (?:soon|quickly)|\bhow many (?:years|months|weeks|days|hours|minutes)|\b(?:durations?|validity|valid)\b|"
     r"\bfire[- ](?:resist|rat)|resistance rating|\bhow much time\b|"
     r"\b(?:long|short)est (?:\w+ )?(?:time|period|duration|interval|wait)\b", "time"),
    (r"\bintervals?\b|\b(?:how soon|when)\b.*\b(?:again|repeated|next)\b", "time frequency length"), (r"\bhow long\b|\b(?:period|length)s?\b", "time length"),
    (r"\bhow (?:wide|high|tall|deep|far|thick|close|near)|\b(?:(?:width|height|depth|distance|clearance|"
     r"spacing|gap|diameter|circle|dimension|offset|setback)s?|headroom|thickness(?:es)?|radi(?:us|i)|apart|(?:wid|high|tall|deep|thick)est|"
     r"(?:long|short)est(?! (?:\w+ )?(?:time|period|duration|interval|wait)\b))\b", "length"),
    (r"\bhow (?:large|big)|\bhow much (?:floor |clear )?(?:space|area|room)|"
     r"\b(?:what|which|minimum|maximum) (?:\w+ ){0,5}(?:area|size|space)s?\b", "area length percent"),
    (r"\b(?:percentages?|per ?cent|proportions?|shares?|fractions?)\b|\bhow much of\b|\bby how much\b", "percent"),
    (r"\bhow many (?!years|months|weeks|days|hours|minutes|times)|\bnumbers? of\b|\boccupant loads?\b", "count"),
    (r"\btemperature|\bhow (?:warm|hot|cold)", "temperature"),
    (r"\bpressure", "pressure"), (r"\bflow|\bair changes?\b", "flow"), (r"\billuminance|\blux\b|\bhow bright|\blighting level", "light"),
    (r"\bhow loud|\bnoise|\bsound level", "sound"), (r"\b(?:gradients?|slopes?|steep(?:est)?|(?:what|how much) fall)\b", "slope"),
    (r"\bvolumes?\b|\bhow much water", "volume"), (r"\bforces?\b|\bhow (?:heavy|strong|hard)|(?<!occupant )\bloads?\b|\bweight", "force pressure"),
    (r"\bspeeds?\b|\bhow fast", "speed"), (r"\bpower\b|\benergy use", "power"),
    (r"\b(?:costs?|prices?|fees?|fines?|penalt(?:y|ies))\b", "money percent"), (r"\b(?:factor|ratio|coefficient)s?\b", "number percent slope power"),
    (r"\b(?:which|what)(?: \w+)? standards?\b", "standard"))]
_SOME_LIMIT = re.compile(r"\b(?:minimum|maximum|least|most|lowest|highest|smallest|largest|shortest|longest|limit|how much)\b", re.I)
_GIVEN = re.compile(r"\w+ (?:(?:of|is|to|at|over|above|exceeding|more than|up to|a) )*(?:"
                    + "|".join(UNITS[k].pattern for k in sorted(MEASURED - {"frequency"}))
                    + r"|\b(?:annually|yearly|monthly|weekly|daily)\b)")


_MEANING = re.compile(
    r"\bwhat (?:is|are) meant by (?P<a>.+)|\bwhat (?:do|does) (?P<b>.+?) (?:mean|stand for)\b|"
    r"\b(?:meaning|definition) of (?P<c>.+)|^\W*what (?:is|are) an? (?P<d>.+)", re.I)


def asked_parts(question):
    """The kinds of quantity asked for, one set for each part of the question: "how wide and how heavy" asks twice.

    A quantity that the question gives itself ("a ramp with a gradient of 1:12") is not what it asks for.
    """
    rest = _GIVEN.sub(" ", question)
    parts = [k for pattern, k in ASKS if pattern.search(rest)]
    return parts or ([MEASURED] if _SOME_LIMIT.search(rest) else [])


def asked_meaning(question):
    """"What does habitable height mean?" -> "habitable height". None when the question does not ask what a term means."""
    m = _MEANING.search(question)
    if not m or (m["d"] and asked_parts(question)):  # "What is a safe distance ...?" asks for a length
        return None
    return next(x for x in m.groupdict().values() if x).strip(" ?.\"'“”‘’")


def asked_kinds(question):
    """Kinds of quantity that can answer the question; empty when it does not ask for one."""
    return set() if asked_meaning(question) else set().union(*asked_parts(question))


_PEOPLE = re.compile(r"\d+ (?:people|persons|occupants|men|women|workers|guests|storeys?)\b", re.I)


def given_kinds(question):
    """Kinds of the quantities that the question gives itself: "Does a 60 sq m room need ...?" -> area.

    Such a question is often answered by a limit of the same kind: "in any room larger than 75 m2".
    """
    given = {kind for kind in MEASURED - {"frequency"} if UNITS[kind].search(question)}
    return given | ({"count"} if _PEOPLE.search(question) else set())


def find_quantities(text, kinds):
    """[(start, end)] of the quantities of the given kinds, each with the words that qualify it."""
    spans = []
    if "frequency" in kinds and _REPEATED.search(text):
        kinds = kinds | {"time"}
    for start, end in sorted(m.span() for kind in kinds for m in UNITS[kind].finditer(text)):
        if spans and start < spans[-1][1]:
            spans[-1] = (spans[-1][0], max(end, spans[-1][1]))
            continue
        before = _BEFORE.search(text[spans[-1][1] if spans else 0:start])
        spans.append((start - len(before[0]) if before else start, end))
    return spans


_ONLY_A_NUMBER = re.compile(r"(?=[^A-Za-z]*\d)[^A-Za-z]*(?:x(?=[^A-Za-z]*\d)[^A-Za-z]*)?")  # "850", "1200 x 1200"


def _kinds_in_header(header):
    """Kinds of the numbers under a column header: "Maximum run (mm)" -> length, "Number of exits" -> count."""
    units = {kind for word in re.findall(r"[^\s(),/]+(?:/\w+)?", header) for kind in MEASURED - {"slope"}
             if UNITS[kind].fullmatch(f"1 {word}")}
    return units or set().union(*(kinds for kinds in asked_parts(header) if kinds != MEASURED)) - {"number"}


def find_cells(row, kinds, given=(), header=()):
    """[(start, end)] of the cells of a table row that hold the asked quantity; None when the row cannot answer.

    A cell is marked when it holds a quantity of an asked kind, or a bare number whose column header names such a kind.
    When the header does not say what a bare number is, the row can answer, but nothing is marked ([]). The first cell is
    usually the label of the row, so it is marked only if no other cell fits. In a cell with running text only the
    quantity is marked.

    kinds: empty when the question does not ask for a kind; then every short cell with a number is marked.
    given: numbers from the question; the cell "1:12" is what was asked about, not the answer.
    header: the header lines above the row. The last one names the columns if it has as many cells as the row.
    """
    cells, at = row.split(" | "), 0
    columns = header[-1].split(" | ") if header else []
    if len(columns) != len(cells):
        columns = [""] * len(cells)
    marked, first, unknown = [], [], []
    for i, (cell, column) in enumerate(zip(cells, columns)):
        numbers = re.findall(r"\d+(?:[.:]\d+)*", cell.replace(",", ""))
        if numbers and not set(numbers) & set(given):
            short = len(cell.split()) <= 5
            spans = find_quantities(cell, kinds) if kinds else [(0, len(cell))] if short else []
            if kinds and not spans and _ONLY_A_NUMBER.fullmatch(cell) and not find_quantities(cell, MEASURED):
                named = _kinds_in_header(column) or ({"count"} if "count" in kinds else set())
                spans = [(0, len(cell))] if named & kinds else []
                if i and not named and kinds - {"frequency", "slope", "money", "standard"}:  # these are never bare numbers
                    unknown.append((at, at + len(cell)))
            elif short and spans:
                spans = [(0, len(cell))]
            (marked if i else first).extend((at + a, at + b) for a, b in spans)
        at += len(cell) + 3
    if len(unknown) == 1 and _kinds_in_header(" ".join(header)) & kinds:  # a header set in several lines
        marked = marked or unknown
    return marked if marked or not kinds else first or ([] if unknown else None)
