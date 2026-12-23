"""The corpus of hostile files, each read through the decode worker the product starts (#567;
the build guide, "Decoders of outside files"): refused with its caller's code for the reason
the file was made to meet, or read, within the child's time and memory, and this process reads
the next file. Changed bytes in valid files are ``test_documents_never_raise.py``'s."""

import tempfile
from pathlib import Path

import pytest

from properties.documents import KINDS, data_file_refusal, run_table_refusal
from properties.hostile_files import CORPUS
from properties.last_input import keep
from properties.profiles import LONG_PROFILES, PROFILE

FILES = {
    name: file for name, file in CORPUS.items() if PROFILE in LONG_PROFILES or not file.at_length
}


def refusal(kind: str, raw: bytes) -> str | None:
    if kind == "run table":
        with tempfile.TemporaryDirectory() as folder:
            return run_table_refusal(Path(folder), raw)
    return data_file_refusal(kind.removesuffix(" file"), raw)


@pytest.mark.parametrize("name", FILES)
def test_a_hostile_file_is_refused_or_read_within_the_limits(name: str) -> None:
    file = FILES[name]
    keep(name)
    said = refusal(file.kind, file.make())
    if file.said is None:
        assert said is None
    else:
        assert said is not None and file.said in said, said


def test_every_reader_in_a_child_has_hostile_files_and_changes_inside_its_parts() -> None:
    kinds = {name for name, kind in KINDS.items() if kind.packing is not None}
    assert {file.kind for file in CORPUS.values()} == kinds
    for name in kinds:
        packing = KINDS[name].packing
        assert packing is not None
        for raw in KINDS[name].valid():
            assert KINDS[name].read(packing.closed(packing.opened(raw)))
