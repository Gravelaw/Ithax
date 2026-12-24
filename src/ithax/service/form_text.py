"""Text that arrives in a multipart form (#480): every part's value and the file's name.

Multipart text does not pass through the JSON reader's Unicode checks: a part sent with a
charset such as UTF-7 can decode to a lone surrogate (``filename="a+2AA-.csv"`` reaches the
service as ``a\\ud800.csv``), which strict UTF-8 cannot encode. ``form_text`` is the one
check every such value passes before any other: it refuses text that is not valid Unicode
(``ithax.strict_json.is_unicode``), a control character other than the ones the part may
hold, and a value longer than the part takes, each as E184 at the part's pointer, never
an exception.
"""

from __future__ import annotations

import unicodedata

from ithax.model.issues import Issue, pointer
from ithax.service.errors import MALFORMED, malformed
from ithax.strict_json import is_unicode

__all__ = ["form_text"]


def form_text(part: str, value: str, *, max_length: int, controls: str = "") -> str:
    """``value``, the text of the form part ``part``, when it is valid Unicode, holds no
    control character but those in ``controls`` and is at most ``max_length`` characters;
    otherwise 400 with E184 at ``/<part>``. The message never repeats the value."""
    problem = _problem(value, max_length, controls)
    if problem is None:
        return value
    issue = Issue(
        code=MALFORMED,
        component=None,
        path=pointer(part),
        message=f"The part '{part}' {problem}.",
        hint=f"Send the part '{part}' as UTF-8 text.",
    )
    raise malformed([issue])


def _problem(value: str, max_length: int, controls: str) -> str | None:
    if not is_unicode(value):
        return "is not valid Unicode text"
    if len(value) > max_length:
        return f"is longer than {max_length:,} characters"
    if any(unicodedata.category(char) == "Cc" and char not in controls for char in value):
        return "holds a control character"
    return None
