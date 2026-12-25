"""The inputs of a calculator, declared once: each ``Field`` gives its part of the JSON Schema
that ``GET /v1/calculators`` shows, and reads the value a request sends (spec 5 "Service and
MCP", Calculators).

A value that is missing, unknown, of the wrong kind or outside its range is an E412 issue at its
place under ``/inputs``; a quantity keeps the unit layer's own code (E123, E140 or E141). Every
number has a least and a greatest value and every list a greatest length, stated in the schema,
so that no input makes the arithmetic overflow and none costs more than its limit allows.
Reading never raises.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeAlias

from ithax.model.issues import Issue, quoted
from ithax.model.units import Dimension, QuantityError, in_unit, read_quantity, units_of
from ithax.strict_json import is_unicode, real_in, whole_in

__all__ = [
    "BAD_INPUT",
    "MOST_ISSUES",
    "Choice",
    "Field",
    "Group",
    "Kind",
    "Level",
    "Name",
    "Number",
    "Place",
    "Problems",
    "QuantityOf",
    "Rows",
    "alike",
    "read_inputs",
    "rounding",
]

#: An input of a calculator is missing, unknown, of the wrong kind or outside its range.
BAD_INPUT = "E412"
#: The most issues one calculation lists: a thousandth unknown input says nothing more.
MOST_ISSUES = 50

Place: TypeAlias = tuple[str | int, ...]


@dataclass
class Problems:
    """The issues of one calculation, in the order found, at most ``MOST_ISSUES``."""

    issues: list[Issue] = field(default_factory=list)

    @property
    def full(self) -> bool:
        return len(self.issues) >= MOST_ISSUES

    def add(self, place: Place, message: str, hint: str, code: str = BAD_INPUT) -> None:
        if not self.full:
            self.issues.append(Issue.at(code, place, message, hint))


class Kind(Protocol):
    """What an input may be. ``read`` gives the value to compute with, or ``None`` after it has
    added an issue; ``title`` is the input's name as the form shows it."""

    def schema(self) -> dict[str, Any]: ...

    def read(self, value: object, title: str, place: Place, problems: Problems) -> object: ...


def _shown(value: float) -> str:
    return f"{value:,.0f}" if value == int(value) and abs(value) >= 1 else f"{value:.12g}"


@dataclass(frozen=True)
class Number:
    """A plain number from ``minimum`` (or above it) to ``maximum``; ``whole`` for a count."""

    minimum: float
    maximum: float
    above_minimum: bool = False
    whole: bool = False

    def schema(self) -> dict[str, Any]:
        least = "exclusiveMinimum" if self.above_minimum else "minimum"
        kind = "integer" if self.whole else "number"
        return {"type": kind, least: self.minimum, "maximum": self.maximum}

    def read(self, value: object, title: str, place: Place, problems: Problems) -> float | None:
        found: float | None
        if self.whole:
            found = whole_in(value, int(self.minimum), int(self.maximum))
        else:
            found = real_in(value, self.minimum, self.maximum, above_minimum=self.above_minimum)
        if found is None:
            kind = "a whole number" if self.whole else "a number"
            least = (
                f"above {_shown(self.minimum)} and at most"
                if self.above_minimum
                else (f"from {_shown(self.minimum)} to")
            )
            wanted = f"{kind} {least} {_shown(self.maximum)}"
            problems.add(place, f"{quoted(title)} must be {wanted}.", f"Give {wanted}.")
        return None if found is None else found + 0  # -0.0 is 0.0


@dataclass(frozen=True)
class QuantityOf:
    """A time or a rate with its unit, read in SI units by the model layer's converter, from
    ``minimum`` to ``maximum`` in SI units; 0 too, with ``zero``."""

    dimension: Dimension
    minimum: float
    maximum: float
    zero: bool = False

    def schema(self) -> dict[str, Any]:
        units = list(units_of(self.dimension))
        return {"type": "string", "examples": [f"10 {units_of(self.dimension)[2]}"], "units": units}

    def read(self, value: object, title: str, place: Place, problems: Problems) -> float | None:
        try:
            quantity = read_quantity(value, self.dimension).magnitude
        except QuantityError as problem:
            message = f"In {quoted(title)}, {problem.message}"
            problems.add(place, message, problem.hint, problem.code)
            return None
        if self.minimum <= quantity <= self.maximum or (self.zero and quantity == 0):
            return quantity
        unit = units_of(self.dimension)[-1 if self.dimension is Dimension.TIME else 0]
        least, most = (f"{in_unit(end, unit):g} {unit}" for end in (self.minimum, self.maximum))
        wanted = f"{'0 or ' if self.zero else ''}from {least} to {most}"
        problems.add(place, f"{quoted(title)} must be {wanted}.", f"Give a value {wanted}.")
        return None


@dataclass(frozen=True)
class Name:
    """A name the user gives a part, of at most ``longest`` characters."""

    longest: int = 64

    def schema(self) -> dict[str, Any]:
        return {"type": "string", "minLength": 1, "maxLength": self.longest}

    def read(self, value: object, title: str, place: Place, problems: Problems) -> str | None:
        if isinstance(value, str) and 0 < len(value) <= self.longest and is_unicode(value):
            return value
        wanted = f"a name of 1 to {self.longest:,} characters"
        problems.add(place, f"{quoted(title)} must be {wanted}.", f"Give {wanted}.")
        return None


@dataclass(frozen=True)
class Choice:
    """One of ``options``, a name for each with the words the form shows."""

    options: Mapping[str, str]

    def schema(self) -> dict[str, Any]:
        return {"oneOf": [{"const": name, "title": text} for name, text in self.options.items()]}

    def read(self, value: object, title: str, place: Place, problems: Problems) -> str | None:
        if isinstance(value, str) and value in self.options:
            return value
        names = ", ".join(f"'{name}'" for name in self.options)
        problems.add(place, f"{quoted(title)} must be one of {names}.", f"Choose one of {names}.")
        return None


@dataclass(frozen=True)
class Level:
    """One of the named ``levels`` of a published table, or a ``number`` of the user's own. A
    name is read as its value in the table."""

    levels: Mapping[str, tuple[str, float]]
    number: Number

    def schema(self) -> dict[str, Any]:
        named = Choice({name: text for name, (text, _) in self.levels.items()})
        return {"anyOf": [named.schema(), self.number.schema()]}

    def read(self, value: object, title: str, place: Place, problems: Problems) -> float | None:
        if isinstance(value, str) and value in self.levels:
            return self.levels[value][1]
        if not isinstance(value, str):
            return self.number.read(value, title, place, problems)
        names = ", ".join(f"'{name}'" for name in self.levels)
        message = f"{quoted(title)} has no level {quoted(value)}."
        problems.add(place, message, f"Choose one of {names}, or give a number.")
        return None


@dataclass(frozen=True)
class Field:
    """One input: its ``name`` in the request, its ``title`` and ``description`` in the form, and
    its ``kind``. One that is not ``required`` is read as ``default`` when it is left out."""

    name: str
    title: str
    kind: Kind
    description: str = ""
    required: bool = True
    default: Any = None

    def schema(self) -> dict[str, Any]:
        shown: dict[str, Any] = {"title": self.title, **self.kind.schema()}
        if self.description:
            shown["description"] = self.description
        if not self.required and self.default is not None:
            shown["default"] = self.default
        return shown


@dataclass(frozen=True)
class Group:
    """An object of ``fields``, read as a ``dict`` of their values."""

    fields: tuple[Field, ...]

    def schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {item.name: item.schema() for item in self.fields},
            "required": [item.name for item in self.fields if item.required],
            "additionalProperties": False,
        }

    def read(
        self, value: object, title: str, place: Place, problems: Problems
    ) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            names = ", ".join(f"'{item.name}'" for item in self.fields)
            message = f"{quoted(title)} must be an object of named inputs."
            problems.add(place, message, f"Give an object with {names}.")
            return None
        before = len(problems.issues)
        self._unknown(value, title, place, problems)
        read: dict[str, Any] = {}
        for item in self.fields:
            if item.name in value:
                here = (*place, item.name)
                read[item.name] = item.kind.read(value[item.name], item.title, here, problems)
            elif item.required:
                problems.add(
                    (*place, item.name),
                    f"{quoted(title)} needs '{item.name}' ({item.title}).",
                    f"Add '{item.name}'.",
                )
            else:
                read[item.name] = item.default
        return read if len(problems.issues) == before else None

    def _unknown(
        self, value: Mapping[str, object], title: str, place: Place, problems: Problems
    ) -> None:
        known = {item.name for item in self.fields}
        for name in value:
            if problems.full:
                return
            if name not in known:
                names = ", ".join(f"'{item.name}'" for item in self.fields)
                problems.add(
                    (*place, name),
                    f"{quoted(title)} has no input {quoted(name)}.",
                    f"Leave it out; the inputs are {names}.",
                )


@dataclass(frozen=True)
class Rows:
    """A list of ``fewest`` to ``most`` values of one ``kind``."""

    kind: Kind
    most: int
    fewest: int = 1

    def schema(self) -> dict[str, Any]:
        items = self.kind.schema()
        return {"type": "array", "items": items, "minItems": self.fewest, "maxItems": self.most}

    def read(self, value: object, title: str, place: Place, problems: Problems) -> list[Any] | None:
        if not isinstance(value, list) or not self.fewest <= len(value) <= self.most:
            wanted = f"a list of {self.fewest:,} to {self.most:,} values"
            problems.add(place, f"{quoted(title)} must be {wanted}.", f"Give {wanted}.")
            return None
        before = len(problems.issues)
        read = []
        for at, item in enumerate(value):
            if problems.full:
                return None
            read.append(self.kind.read(item, f"{title}, item {at + 1}", (*place, at), problems))
        return read if len(problems.issues) == before else None


def rounding(values: Sequence[float]) -> float:
    """How far ``values`` may be from the numbers meant: how finely the largest is told from the
    next number, and nothing for whole numbers, which are held exactly."""
    if all(float(one).is_integer() for one in values):
        return 0.0
    return math.ulp(max(abs(one) for one in values))


def alike(values: Sequence[float]) -> bool:
    """Whether ``values`` differ by no more than rounding, as 0.3 does from 0.1 + 0.2: such a
    difference says nothing of how they vary."""
    return max(values) - min(values) <= 8 * rounding(values)


def read_inputs(
    fields: Sequence[Field], inputs: object, title: str, problems: Problems
) -> dict[str, Any] | None:
    """The values of ``inputs`` for ``fields``, or ``None`` with at least one issue."""
    return Group(tuple(fields)).read(inputs, title, ("inputs",), problems)
