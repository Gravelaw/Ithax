"""Format versions for the version tests, derived from the reader's (spec 1 "Versioning"),
so that a new format minor changes only the tests that name it (M19 adds several)."""

from ithax.model.migration import FORMAT_VERSION

__all__ = ["ABOVE_READER", "READER_VERSIONS"]

_MINOR = int(FORMAT_VERSION.split(".")[1])

#: Every version the reader opens, 0.0 to its own.
READER_VERSIONS = [f"0.{minor}" for minor in range(_MINOR + 1)]
#: The first minor above the reader's.
ABOVE_READER = f"0.{_MINOR + 1}"
