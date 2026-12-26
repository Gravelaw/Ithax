"""Python entry points that bring a part of Ithax: a domain (``ithax.model.domain``) or an
engine (``ithax.engines.registry``), from Ithax's own package or from another (spec 1 "Engine
contract"; #604, #816).

``find`` loads each entry point of a group inside a guard. Left out, never fatal, each with an
E103 issue that names its package and a line in the log:

- an entry point of another package that takes the name of one of the product's own, without
  importing it;
- every entry point whose name is shared with another, without importing either;
- one that fails to import, or whose object ``read`` refuses.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib.metadata import EntryPoint
from types import MappingProxyType

from ithax.model.issues import Issue

__all__ = ["Found", "Refused", "find", "in_words"]

_log = logging.getLogger(__name__)


class Refused(Exception):
    """Why an object that loaded cannot be used, as the end of "... is left out: "."""


@dataclass(frozen=True)
class Found[T]:
    """What the entry points of a group gave, by name, and an E103 for each left out."""

    items: Mapping[str, T]
    issues: tuple[Issue, ...]


def find[T](
    points: Iterable[EntryPoint],
    noun: str,
    reserved: Collection[str],
    read: Callable[[str, object], T],
) -> Found[T]:
    """What each of ``points`` gives, in name order. ``noun`` says what one is ("engine"),
    ``reserved`` holds the names of the product's own, and ``read`` turns an entry point's
    name and the object it loads into what is kept, or raises ``Refused``."""
    items: dict[str, T] = {}
    issues: list[Issue] = []
    named: list[EntryPoint] = []
    for point in sorted(points, key=lambda point: point.name):
        if point.name in reserved and not _is_product(point):
            issues.append(_left_out(noun, [point], f"Ithax's own {noun} has this name"))
        else:
            named.append(point)
    for name, count in Counter(point.name for point in named).items():
        sharing = [point for point in named if point.name == name]
        if count > 1:
            issues.append(_left_out(noun, sharing, "they share one name"))
            continue
        try:
            items[name] = read(name, sharing[0].load())
        except KeyboardInterrupt:  # the user's
            raise
        except Refused as refused:
            issues.append(_left_out(noun, sharing, str(refused)))
        except BaseException as error:  # sys.exit() in a module, a panic in a Rust one
            why = f"it failed to load ({in_words(error)})"
            issues.append(_left_out(noun, sharing, why, error=True))
    return Found(MappingProxyType(items), tuple(issues))


def in_words(error: BaseException) -> str:
    """An extension's error in words, cut at 500 characters; its own ``__str__`` may fail too."""
    try:
        said = f"{type(error).__name__}: {error}"
        return said if len(said) <= 500 else f"{said[:500]}..."
    except Exception:
        return type(error).__name__


def _is_product(point: EntryPoint) -> bool:
    """Whether the entry point is of the product's own package, whatever it names. One made
    without a package (a test's) goes by its value."""
    package = getattr(point, "dist", None)
    return point.value.startswith("ithax.") if package is None else package.name == "ithax"


def _source(point: EntryPoint) -> str:
    """The package an entry point comes from, with its version, and the object it names."""
    package = getattr(point, "dist", None)
    if package is None:
        return point.value
    # A package whose metadata names neither gives None for each.
    return f"{package.name or 'a package without a name'} {package.version or ''}".strip() + (
        f", {point.value}"
    )


def _left_out(noun: str, points: Sequence[EntryPoint], why: str, *, error: bool = False) -> Issue:
    """E103 for the entry points of one name that are left out, after logging it; with
    ``error``, the log holds the exception being handled too."""
    sources = "; ".join(_source(point) for point in points)
    own = all(_is_product(point) for point in points)
    kind = f"Ithax's own {noun}" if own else f"The {noun} extension"
    message = f"{kind} {points[0].name!r} ({sources}) is left out: {why}."
    _log.warning("%s", message, exc_info=error)
    return Issue(
        "E103",
        None,
        "",
        message,
        ("Install Ithax again" if own else "Update or uninstall the package")
        + f", then start Ithax again. The other {noun}s work.",
    )
