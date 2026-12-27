"""A template's ``inputs``: the few numbers a user replaces with their own (spec 4 "Template
package", "Build mode"; #599).

An input is ``{"label", "place", "help"?}``: a sentence with one ``BLANK`` where the number goes,
and a spec 3 model edit without its value, a ``set_parameter``, a ``set_setting`` or a
``set_path``. ``input_problems`` returns what is wrong with a list of them for a model file's
document; nothing here raises on odd input.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any, NamedTuple

from ithax import strict_json
from ithax.model.catalogue import BlockType
from ithax.model.edits import apply_edits, parse_pointer
from ithax.model.issues import pointer
from ithax.model.units import quantity_dimension
from ithax.templates.lesson import count_words

__all__ = [
    "BLANK",
    "MAX_HELP_WORDS",
    "MAX_INPUTS",
    "MIN_INPUTS",
    "InputProblem",
    "holds",
    "input_problems",
]

#: Where the value goes in the words of a key measure or an input, "…"; one with the
#: findings' ``BLANK``, a layer that this one does not read.
BLANK = "\N{HORIZONTAL ELLIPSIS}"
#: Spec 4: two to six inputs, each with at most this much help.
MIN_INPUTS = 2
MAX_INPUTS = 6
MAX_HELP_WORDS = 30

#: The keys of a place, by the edit it is.
_PLACES = {
    "set_parameter": {"edit", "id"},
    "set_setting": {"edit", "id", "path"},
    "set_path": {"edit", "path"},
}
_MISSING = object()


class InputProblem(NamedTuple):
    """A rule the inputs break: ``path`` is a JSON Pointer into the list."""

    path: str
    message: str
    hint: str


def _followed(value: object, path: str) -> object:
    """What ``value`` holds at a JSON Pointer, or ``_MISSING``. A parameter reference is a value
    of its own: nothing is read inside it."""
    segments = parse_pointer(path)
    if not segments:
        return _MISSING
    for segment in segments:
        if isinstance(value, dict) and segment in value and not segment.startswith("$"):
            value = value[segment]
        elif isinstance(value, list) and segment in map(str, range(len(value))):
            value = value[int(segment)]
        else:
            return _MISSING
    return value


def _setting(document: Mapping[str, Any], component: object, path: str) -> object:
    listed = document.get("components")
    items = listed if isinstance(listed, list) else []
    found = next((item for item in items if item.get("id") == component), None)
    return _MISSING if found is None else _followed(found.get("params"), path)


def holds(document: Mapping[str, Any], component: str, path: str) -> bool:
    """Whether the component of the model file holds a setting at the ``set_setting`` path."""
    return _setting(document, component, path) is not _MISSING


def _value(document: Mapping[str, Any], place: Mapping[str, str]) -> object:
    """What the model holds at an input's place, or ``_MISSING``."""
    if place["edit"] == "set_parameter":
        parameters = document.get("parameters")
        found = parameters.get(place["id"]) if isinstance(parameters, dict) else None
        return found.get("value", _MISSING) if isinstance(found, dict) else _MISSING
    if place["edit"] == "set_setting":
        return _setting(document, place["id"], place["path"])
    return _followed(document, place["path"])


def _is_number(value: object) -> bool:
    """A number, a quantity such as ``"2 min"``, or a number written as an expression."""
    if isinstance(value, str):
        try:
            float(value)
        except ValueError:
            return quantity_dimension(value) is not None
        return True
    return strict_json.is_number(value)


def _is_one_number(value: object) -> bool:
    """A number, or a distribution with one number to set, as an exponential's mean."""
    if isinstance(value, dict) and isinstance(value.get("dist"), str):
        fields = [item for key, item in value.items() if key != "dist"]
        return len(fields) == 1 and _is_number(fields[0])
    return _is_number(value)


def _number_place(document: Mapping[str, Any], place: object) -> object:
    """``place``, a distribution's as its one number's: the same number is one place."""
    if not isinstance(place, dict) or not _is_place(place) or "path" not in place:
        return place
    value = _value(document, place)
    if not _is_one_number(value) or not isinstance(value, dict):
        return place
    (key,) = (key for key in value if key != "dist")
    return {**place, "path": place["path"] + pointer(key)}


def _is_place(place: object) -> bool:
    if not isinstance(place, dict) or not all(isinstance(item, str) for item in place.values()):
        return False
    return set(place) == _PLACES.get(place.get("edit", ""))


def _of_one(
    item: object, document: Mapping[str, Any], types: Mapping[str, BlockType]
) -> Iterator[InputProblem]:
    if not isinstance(item, dict) or not {"label", "place"} <= set(item) <= {
        "label",
        "place",
        "help",
    }:
        yield InputProblem(
            "",
            "The input is not an object {label, place, help?}.",
            "Give it a 'label', a 'place' and, if it helps, a 'help'.",
        )
        return
    label = item["label"]
    if not isinstance(label, str) or label.count(BLANK) != 1:
        yield InputProblem(
            "/label",
            f"The input's label is not a sentence with one '{BLANK}' for its value.",
            f"Write it as 'A customer arrives every {BLANK}'.",
        )
    text = item.get("help")
    if "help" in item and not (isinstance(text, str) and 1 <= count_words(text) <= MAX_HELP_WORDS):
        yield InputProblem(
            "/help",
            f"The input's help is not a text of 1 to {MAX_HELP_WORDS:,} words.",
            "Shorten it, or leave 'help' out.",
        )
    place = item["place"]
    if not _is_place(place):
        yield InputProblem(
            "/place",
            "The input's place is not a model edit without its value.",
            "Use set_parameter {id}, set_setting {id, path} or set_path {path}.",
        )
        return
    value = _value(document, place)
    # The edit is tried with the value there, so that a place no edit reaches is refused.
    if (
        not _is_one_number(value)
        or apply_edits(document, [{**place, "value": value}], types).model is None
    ):
        yield InputProblem(
            "/place",
            "The input's place holds no number, quantity or distribution with one number that "
            "an edit can set.",
            "Name a place that model.json has; where a setting uses a parameter, name the "
            "parameter.",
        )


def input_problems(
    inputs: object, document: Mapping[str, Any], types: Mapping[str, BlockType]
) -> list[InputProblem]:
    """What is wrong with a template's ``inputs``, for its model file's document."""
    if not isinstance(inputs, list) or not MIN_INPUTS <= len(inputs) <= MAX_INPUTS:
        return [
            InputProblem(
                "",
                f"template.json's 'inputs' is not an array of {MIN_INPUTS} to {MAX_INPUTS} inputs.",
                "List the few numbers that a user replaces with their own.",
            )
        ]
    problems: list[InputProblem] = []
    places: list[object] = []
    for index, item in enumerate(inputs):
        for path, message, hint in _of_one(item, document, types):
            problems.append(InputProblem(pointer(index) + path, message, hint))
        place = _number_place(document, item.get("place")) if isinstance(item, dict) else None
        if place is not None and place in places:
            problems.append(
                InputProblem(
                    pointer(index, "place"),
                    "Two inputs name the same place.",
                    "Leave one of them out.",
                )
            )
        places.append(place)
    return problems
