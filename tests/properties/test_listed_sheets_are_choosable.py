"""Property: every worksheet title ``read_table`` lists is a ``sheet`` the upload takes
(review of PR #489, the second finding of the class).

A workbook's titles reach a client in ``sheets``, and the client chooses one by sending
it back as the part ``sheet``. Whatever a title holds that a workbook can store (any XML
character but the few Excel forbids), the form text check takes it and the title reads.
"""

import io

import openpyxl
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.model.data_files import read_table
from ithax.service.data import _CONTROLS, MAX_FORM_BYTES
from ithax.service.form_text import form_text
from properties.profiles import examples

#: The characters an XML 1.0 document holds, less those Excel forbids in a title.
_XML = st.characters(
    codec="utf-8",
    exclude_characters="\\*?:/[]'",
).filter(lambda char: char in "\t\n\r" or ord(char) >= 0x20)
TITLES = st.text(_XML, min_size=1, max_size=31).filter(lambda text: text.strip() != "")


def _workbook(title: str) -> bytes:
    workbook = openpyxl.Workbook()
    first = workbook.active
    assert first is not None
    first.title = "Notes"
    sheet = workbook.create_sheet(title)
    for row in (("minutes",), (10,), (20,)):
        sheet.append(list(row))
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


# Each example starts two child processes since #561, about 0.64 s together.
@settings(max_examples=examples(60, at_most=100))
@given(TITLES)
def test_every_listed_title_is_taken_as_a_sheet(title: str) -> None:
    if title == "Notes":
        return
    raw = _workbook(title)
    listed = read_table(raw, "xlsx", sheet=title).sheets
    for name in listed:
        assert form_text("sheet", name, max_length=MAX_FORM_BYTES, controls=_CONTROLS["sheet"])
    assert read_table(raw, "xlsx", sheet=listed[1]).records == 2
