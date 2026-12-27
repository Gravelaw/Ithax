"""The corpus of hostile files, each read through the decode worker the product starts (#567;
the build guide, "Decoders of outside files"): refused with its caller's code for the reason
the file was made to meet, or read, within the child's time and memory, and this process reads
the next file. Changed bytes in valid files are ``test_documents_never_raise.py``'s."""

import sys
import tempfile
from pathlib import Path

import pytest

from platforms import posix_only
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


#: How a child can end, as the end of a script run in its place, and whether that is our
#: reader's fault. The long traceback is over the 2,000 bytes kept of a child's errors.
ENDS = {
    "a short traceback": ("exec {python} -c 'raise ValueError(1)'", True),
    "a long traceback": ("exec {python} -c 'raise ValueError(\"x\" * 5000)'", True),
    "a status of its own and no words": ("exit 3", True),
    "too many words": ("exec {python} -c 'raise ValueError(\"x\" * 100_000)'", True),
    "an abort": ("kill -ABRT $$", False),
    "an abort after a traceback": ("echo Traceback >&2; kill -ABRT $$", False),
}


@pytest.mark.parametrize("kind", ["parquet file", "xlsx file", "run table"])
@pytest.mark.parametrize("end", ENDS)
@posix_only("the child is a shell script")
def test_a_child_that_raised_fails_the_property_and_an_abort_is_a_refusal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, kind: str, end: str
) -> None:
    ending, raised = ENDS[end]
    script = tmp_path / "child"
    script.write_text("#!/bin/sh\n" + ending.format(python=f'"{sys.executable}"') + "\n")
    script.chmod(0o755)
    raw = KINDS[kind].valid()[0]
    monkeypatch.setattr(sys, "executable", str(script))
    if not raised:
        assert refusal(kind, raw) is not None
        return
    with pytest.raises(AssertionError, match=r"^(exit: status [0-9]|answer: )"):
        refusal(kind, raw)


def test_every_reader_in_a_child_has_hostile_files_and_changes_inside_its_parts() -> None:
    kinds = {name for name, kind in KINDS.items() if kind.packing is not None}
    # A project's zip is read in the service: its bounds are in ``test_project_import.py``.
    assert {file.kind for file in CORPUS.values()} == kinds - {"project's zip"}
    for name in kinds:
        packing = KINDS[name].packing
        assert packing is not None
        for raw in KINDS[name].valid():
            assert KINDS[name].read(packing.closed(packing.opened(raw)))
