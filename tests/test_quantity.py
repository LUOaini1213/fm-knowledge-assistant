"""Which quantity a question asks for, and where quantities stand in a sentence."""
import time

import pytest

from fmka.quantity import MEASURED, asked_kinds, asked_meaning, asked_parts, find_cells, find_quantities, given_kinds


@pytest.mark.parametrize("question, kinds", [
    ("How wide must an exit door be?", {"length"}),
    ("How often must a duct be cleaned?", {"frequency"}),
    ("How many times a year must a duct be cleaned?", {"frequency"}),
    ("What is the longest time a pump may take?", {"time"}),
    ("What is the shortest waiting period after painting?", {"time", "length"}),
    ("What is the longest ramp allowed?", {"length"}),
    ("What logging interval is needed?", {"time", "frequency", "length"}),
    ("What does habitable height mean?", set()),                     # asks for a definition, not for a height
    ("What is meant by travel distance?", set()),
    ("What is a safe distance from a window?", {"length"}),          # "What is a ...?" can ask for a quantity
    ("What fire resistance rating do the walls need?", {"time"}),
    ("How many exits does a hall need?", {"count"}),
    ("How many years is the certificate valid?", {"time"}),
    ("What is the maximum occupant load of a storey?", {"count"}),
    ("What pressure and flow rate must a sprinkler reach?", {"pressure", "flow"}),
    ("What percentage of flats must be opened?", {"percent"}),
    ("How bright must a desk be lit?", {"light"}),
    ("How loud must the alarm be?", {"sound"}),
    ("What is the steepest slope of an exit ramp?", {"slope"}),
    ("Which standard covers voice alarms?", {"standard"}),
    ("What does a permit cost?", {"money", "percent"}),
    ("How long must the handle be?", {"length", "time"}),           # a length or a duration: both can answer
    ("How large must the opening be?", {"area", "length", "percent"}),
    ("What K factor must the sprinkler have?", {"number", "percent", "slope", "power"}),
    ("Who may sign the report?", set()),                             # not a quantity
    ("Where may a loading area be placed?", set()),                  # "area" is part of a name here
])
def test_asked_kinds(question, kinds):
    assert asked_kinds(question) == kinds


def test_a_quantity_given_in_the_question_is_not_the_asked_one():
    assert asked_kinds("What is the steepest gradient of a ramp?") == {"slope"}
    assert asked_kinds("What is the maximum run of a ramp with a gradient of 1:12?") == MEASURED  # some limit, not only a slope
    assert asked_kinds("Who checks a ramp that is 30 m long?") == set()


@pytest.mark.parametrize("text, kinds, found", [
    ("a clear width of not less than 850mm.", {"length"}, ["not less than 850mm"]),
    ("between 460 mm and 480 mm from the wall", {"length"}, ["between 460 mm", "480 mm"]),
    ("between 460 and 480 mm from the wall", {"length"}, ["between 460 and 480 mm"]),
    ("of at least 1-hr or ½-hr fire resistance", {"time"}, ["at least 1-hr", "½-hr"]),
    ("at 5-yearly intervals", {"time"}, ["5-yearly"]),
    ("once every 12 months", {"time"}, ["once every 12 months"]),
    ("tested at least once a year.", {"frequency"}, ["at least once a year"]),
    ("done two times a year or twice daily", {"frequency"}, ["two times a year", "twice daily"]),
    ("checked every month and each week", {"frequency"}, ["every month", "each week"]),
    ("a quarterly check, or 3 times per week", {"frequency"}, ["quarterly", "3 times per week"]),
    ("at intervals of not more than 3 years", {"frequency"}, ["not more than 3 years"]),
    ("tested at 1.5 times the pressure for 2 hours", {"frequency"}, []),
    ("shall close within 90 seconds", {"frequency"}, []),            # a duration is no answer to "how often"
    ("is done once a year", {"time"}, []),                           # and a frequency none to "how many minutes"
    ("every day of the week", {"length"}, []),
    ("shall not exceed 200 persons", {"count"}, ["not exceed 200 persons"]),
    ("at least two exits in 3 months", {"count"}, ["at least two"]),
    ("a floor of 5,000 m2 is 20 m long", {"area"}, ["5,000 m2"]),
    ("not steeper than 1 in 10", {"slope"}, ["not steeper than 1 in 10"]),
    ("a point above 300ºC", {"temperature"}, ["above 300ºC"]),
    ("a temperature of 25°C on a slope of 5°", {"slope"}, ["5°"]),
    ("comply with SS 578 and Cl.2.3.9", {"standard"}, ["SS 578"]),
    ("see Table 4 and Cl.2.3.9 of SS 578 for details", MEASURED | {"count"}, []),
    ("2 kN/m2 is not 2 m", {"length"}, ["2 m"]),
    ("the K factor shall be 11.5. See clause 9.2, Cl.4.2 and Table 5.1", {"number"}, ["11.5"]),
    ("a width of 1.5 m, 2.5% or 0.65 mm", {"number"}, []),
])
def test_find_quantities(text, kinds, found):
    assert [text[a:b] for a, b in find_quantities(text, kinds)] == found


@pytest.mark.parametrize("row, kinds, given, found", [
    ("51 - 200 | 2 | 1.20m", {"length"}, (), ["1.20m"]),             # the cell with the right unit
    ("51 - 200 | 2 | 1.20m", {"count"}, (), ["2"]),                  # metres cannot answer "how many"
    ("51 - 200 | 2 | 1.20m", set(), (), ["2", "1.20m"]),             # nothing is known about the question
    ("1:12 | 6000", {"slope"}, (), ["1:12"]),                        # the first cell, when no other can be meant
    ("up to 24 m | 45 m", {"length"}, (), ["45 m"]),
    ("51 - 200 | 45", {"length"}, (), []),                           # may be the answer, but nobody says what 45 is
    ("51 - 200 | 45", {"frequency"}, (), None),                      # never a bare number
    ("6000 | 1:12", MEASURED, ("1:12",), None),                      # what was asked about is not the answer
    ("Pool | 15%", {"length"}, (), None),
    ("Pool | 6 h", {"length"}, (), None),                            # hours cannot answer "how deep"
    ("Fire damper | (Labels issued) | 2. Air leakage test and", {"time"}, (), None),  # a number is not enough
    ("Class A | a wall that is at least 100 mm thick on both sides", {"length"}, (), ["at least 100 mm"]),
])
def test_find_cells(row, kinds, given, found):
    spans = find_cells(row, kinds, given)
    assert (None if spans is None else [row[a:b] for a, b in spans]) == found


@pytest.mark.parametrize("header, kinds, found", [
    (["Gradient | Maximum run (mm)"], {"length"}, ["6000"]),
    (["Gradient | Maximum run (mm)"], {"slope"}, ["1:12"]),           # never the 6000 mm
    (["Gradient | Number of landings"], {"length"}, None),            # the header says that it is no length
    (["Gradient | Number of landings"], {"count"}, ["6000"]),
    (["Gradient | Maximum run | Colour", "of ramp (mm) | contrast"], {"length"}, ["6000"]),  # a header of two lines
    (["Gradient | Maximum run | Colour", "of ramp | contrast"], {"length"}, []),
])
def test_the_column_header_says_what_a_bare_number_is(header, kinds, found):
    row = "1:12 | 6000"
    spans = find_cells(row, kinds, (), header)
    assert (None if spans is None else [row[a:b] for a, b in spans]) == found


@pytest.mark.parametrize("question, term", [
    ("What does habitable height mean?", "habitable height"), ("What does “TGSI” stand for?", "TGSI"),
    ("What is meant by an atrium?", "an atrium"), ("What is the definition of a storey?", "a storey"),
    ("What is an atrium?", "atrium"), ("What is a safe distance from a window?", None), ("How wide is an atrium?", None),
    ("What is the height of an atrium?", None)])
def test_a_question_for_the_meaning_of_a_term(question, term):
    assert asked_meaning(question) == term


def test_the_parts_of_a_question_that_asks_two_things():
    assert asked_parts("How often must it be checked and how high must it be?") == [{"frequency"}, {"length"}]
    assert asked_parts("How wide must it be?") == [{"length"}] and asked_parts("Who checks it?") == []


def test_a_cell_with_a_size_of_two_numbers_is_a_length_under_its_header():
    header = ["Clear width of door (mm) | Clear floor space (mm)"]
    assert find_cells("800 | 1200 x 1200", {"length"}, ["800"], header) == [(6, 17)]
    assert find_cells("800 | see x 1200 for", {"length"}, ["800"], header) is None


def test_a_rate_is_a_quantity_and_a_long_row_of_numbers_takes_no_time():
    assert [t[a:b] for t in ("200 per 100 sq m gross floor area",) for a, b in find_quantities(t, {"count"})] == ["200"]
    started = time.perf_counter()
    find_cells("Load | " + "12.5 " * 5000 + "kW", {"length"}, [], ["Item | Width (mm)"])
    assert time.perf_counter() - started < 2


@pytest.mark.parametrize("question, kinds", [
    ("Does a 60 sq m room need a loop?", {"area"}), ("Must the door of a room for 60 people open outwards?", {"count"}),
    ("May a 50 kW unit hang from the ceiling?", {"power"}), ("Can one lift serve two floors every day?", set())])
def test_what_kind_of_quantity_the_question_gives(question, kinds):
    assert given_kinds(question) == kinds


@pytest.mark.parametrize("question, kind", [
    ("How hard may a door be to push?", "force"), ("What fall should the pipe have?", "slope"), ("How soon must the check be repeated?", "frequency"),
    ("What air change must the fan give?", "flow")])
def test_everyday_ways_to_ask_for_a_quantity(question, kind):
    assert kind in asked_kinds(question)


@pytest.mark.parametrize("one, several", [
    ("Between what height do the lamps hang?", "Between what heights do the lamps hang?"), ("What width is allowed?", "What widths are allowed?"),
    ("What clearance applies?", "What clearances apply?"), ("What radius fits?", "What radii fit?"), ("What slope is safe?", "What slopes are safe?"),
    ("What load is safe?", "What loads are safe?"), ("What fee is due?", "What fees are due?"), ("What percentage counts?", "What percentages count?")])
def test_a_measure_can_stand_in_the_plural(one, several):
    assert asked_kinds(one) == asked_kinds(several) != set()


@pytest.mark.parametrize("text, found", [
    ("the total daily refuse output of the block", []), ("yearly labour savings", []), ("a monthly wage", []),  # how large, not how often
    ("Bins are washed daily.", ["daily"]), ("inspected yearly or earlier", ["yearly"]), ("cleaned daily to prevent smells", ["daily"]),
    ("a quarterly review", ["quarterly"]), ("monthly maintenance", ["monthly"]), ("weekly cleaning", ["weekly"]), ("once annually and", ["once annually"])])
def test_daily_in_front_of_an_amount_is_no_answer_to_how_often(text, found):
    assert [text[a:b] for a, b in find_quantities(text, {"frequency"})] == found
