"""Which quantity a question asks for, and where quantities stand in a sentence."""
import pytest

from fmka.quantity import MEASURED, asked_kinds, find_cells, find_quantities


@pytest.mark.parametrize("question, kinds", [
    ("How wide must an exit door be?", {"length"}),
    ("How often must a duct be cleaned?", {"time"}),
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
    ("1:12 | 6000", MEASURED, ("1:12",), ["6000"]),
    ("6000 | 1:12", MEASURED, ("1:12",), []),                        # what was asked about is not the answer
    ("Pool | 6 h", {"length"}, (), []),                              # hours cannot answer "how deep"
    ("Class A | a wall that is at least 100 mm thick on both sides", {"length"}, (), ["at least 100 mm"]),
])
def test_find_cells(row, kinds, given, found):
    assert [row[a:b] for a, b in find_cells(row, kinds, given)] == found
