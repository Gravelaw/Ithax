"""``ithax.files``: the one way the product replaces a file (#99, P5)."""

import os
import shutil
import stat
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from deep_folders import DEEP, deep_folder
from ithax import files
from ithax.files import (
    atomic_write,
    atomic_write_with,
    is_temporary,
    move,
    open_read,
    remove,
    remove_tree,
    temporary_path,
    write_synced,
)
from platforms import posix_only
from sqlite_leftovers import writes_in_progress


@pytest.fixture
def umask_077() -> Iterator[None]:
    previous = os.umask(0o077)
    try:
        yield
    finally:
        os.umask(previous)


def test_a_new_file_is_written_and_nothing_else_is_left(tmp_path: Path) -> None:
    target = tmp_path / "a.json"
    atomic_write(target, b"{}\n")
    assert target.read_bytes() == b"{}\n"
    assert [path.name for path in tmp_path.iterdir()] == ["a.json"]


def test_an_existing_file_is_replaced(tmp_path: Path) -> None:
    target = tmp_path / "a.json"
    target.write_bytes(b"old")
    atomic_write(target, b"new")
    assert target.read_bytes() == b"new"


def test_the_temporary_is_beside_the_target_and_named_for_process_and_thread(
    tmp_path: Path,
) -> None:
    temporary = temporary_path(tmp_path / "a.json")
    assert temporary.parent == tmp_path
    assert f".{os.getpid()}." in temporary.name and temporary.name.startswith(".")
    assert temporary.name.endswith(".tmp")


def test_the_temporary_name_is_short_whatever_the_target_name(tmp_path: Path) -> None:
    """Review of PR #480: a long target name (200 bytes) must not make a temporary name past
    a file system's 255 bytes; two targets in one folder still have two temporaries."""
    long = tmp_path / ("\u65e5" * 65 + "a.csv")
    temporary = temporary_path(long)
    assert len(temporary.name.encode("utf-8")) <= 64
    assert temporary_path(tmp_path / "b.json") != temporary_path(tmp_path / "c.json")
    atomic_write(long, b"x")
    assert long.read_bytes() == b"x"


def test_a_leftover_temporary_is_replaced(tmp_path: Path) -> None:
    target = tmp_path / "a.json"
    temporary_path(target).write_bytes(b"left over")
    atomic_write(target, b"new")
    assert target.read_bytes() == b"new"
    assert [path.name for path in tmp_path.iterdir()] == ["a.json"]


@posix_only("Windows has no such modes")
def test_a_mode_is_given_exactly_whatever_the_umask(tmp_path: Path, umask_077: None) -> None:
    target = tmp_path / "a.json"
    atomic_write(target, b"x", mode=0o640)
    assert stat.S_IMODE(target.stat().st_mode) == 0o640


@posix_only("Windows has no such modes")
def test_without_a_mode_the_umask_applies(tmp_path: Path, umask_077: None) -> None:
    target = tmp_path / "a.json"
    atomic_write(target, b"x")
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_a_failing_writer_leaves_the_old_file_and_no_temporary(tmp_path: Path) -> None:
    target = tmp_path / "a.json"
    target.write_bytes(b"old")

    def writer(temporary: Path) -> None:
        temporary.write_bytes(b"half")
        raise RuntimeError("stopped")

    with pytest.raises(RuntimeError, match="stopped"):
        atomic_write_with(target, writer)
    assert target.read_bytes() == b"old"
    assert [path.name for path in tmp_path.iterdir()] == ["a.json"]


def test_a_failing_rename_removes_the_temporary(tmp_path: Path) -> None:
    target = tmp_path / "a.json"
    target.mkdir()
    with pytest.raises(OSError):
        atomic_write(target, b"x")
    assert [path.name for path in tmp_path.iterdir()] == ["a.json"]
    assert target.is_dir()


def test_the_file_and_its_folder_are_flushed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    synced: list[Path] = []
    monkeypatch.setattr(files, "_sync", synced.append)
    target = tmp_path / "a.json"
    atomic_write(target, b"x")
    assert synced == [temporary_path(target), tmp_path]


def test_a_folder_that_cannot_be_opened_is_not_flushed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = files._sync

    def sync(path: Path) -> None:
        if path == tmp_path:
            raise PermissionError("a folder cannot be opened here (Windows)")
        real(path)

    monkeypatch.setattr(files, "_sync", sync)
    atomic_write(tmp_path / "a.json", b"x")
    assert (tmp_path / "a.json").read_bytes() == b"x"


def held_by_windows(code: int) -> PermissionError:
    """What Windows raises for a rename of a file a program has open."""
    refused = PermissionError("the file is used by another process")
    refused.winerror = code  # type: ignore[attr-defined]
    return refused


@pytest.mark.parametrize("code", [5, 32])
def test_a_rename_waits_while_another_program_holds_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """#833: a virus scanner opens a file just written, and Windows then refuses its rename."""
    real, refusals = os.replace, [held_by_windows(code)] * 3

    def replace(source: Path, target: Path) -> None:
        if refusals:
            raise refusals.pop()
        real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    atomic_write(tmp_path / "a.json", b"x")
    assert not refusals
    assert (tmp_path / "a.json").read_bytes() == b"x"


def test_a_file_held_for_good_ends_the_rename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[Path] = []

    def replace(source: Path, target: Path) -> None:
        calls.append(source)
        raise held_by_windows(32)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(files, "HELD_WAIT_S", 0.1)
    with pytest.raises(PermissionError):
        move(tmp_path / "a", tmp_path / "b")
    assert len(calls) > 1


def test_a_removal_waits_while_another_program_holds_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "record.json"
    path.write_bytes(b"{}")
    real, refusals = Path.unlink, [held_by_windows(32)] * 3

    def unlink(self: Path, missing_ok: bool = False) -> None:
        if refusals:
            raise refusals.pop()
        real(self, missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    remove(path)
    assert not refusals and not path.exists()
    remove(path)  # which is not there


def test_a_rename_refused_for_another_reason_is_not_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[Path] = []

    def replace(source: Path, target: Path) -> None:
        calls.append(source)
        raise PermissionError("the folder is not yours")

    monkeypatch.setattr(os, "replace", replace)
    with pytest.raises(PermissionError):
        move(tmp_path / "a", tmp_path / "b")
    assert len(calls) == 1


@pytest.mark.parametrize(("windows", "refusals"), [(True, 2), (True, 10**6), (False, 1)])
def test_a_read_waits_while_the_file_is_replaced_on_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, windows: bool, refusals: int
) -> None:
    path = tmp_path / "manifest.json"
    path.write_bytes(b"{}")
    monkeypatch.setattr(files, "_WINDOWS", windows)
    monkeypatch.setattr(files, "HELD_WAIT_S", 0.2)
    opened, asked = Path.open, []

    def refuse(self: Path, mode: str = "r") -> object:
        asked.append(self)
        if len(asked) <= refusals:
            raise PermissionError(13, "Permission denied")
        return opened(self, mode)

    monkeypatch.setattr(Path, "open", refuse)
    if refusals == 2:
        with open_read(path) as file:
            assert file.read() == b"{}"
        return
    with pytest.raises(PermissionError):
        open_read(path)
    assert len(asked) > 1 if windows else len(asked) == 1


def test_a_read_is_tried_again_however_slow_the_first_try_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A machine that stalled for longer than the wait at the first refusal gave up at once."""
    path = tmp_path / "manifest.json"
    path.write_bytes(b"{}")
    monkeypatch.setattr(files, "_WINDOWS", True)
    monkeypatch.setattr(files, "HELD_WAIT_S", 0.0)
    opened, asked = Path.open, []

    def refuse_once(self: Path, mode: str = "r") -> object:
        asked.append(self)
        if len(asked) == 1:
            raise PermissionError(13, "Permission denied")
        return opened(self, mode)

    monkeypatch.setattr(Path, "open", refuse_once)
    with open_read(path) as file:
        read = file.read()
    monkeypatch.undo()
    assert read == b"{}"


def test_write_synced_writes_and_flushes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    synced: list[Path] = []
    monkeypatch.setattr(files, "_sync", synced.append)
    target = tmp_path / "a.tmp"
    write_synced(target, b"x")
    assert target.read_bytes() == b"x"
    assert synced == [target]


@pytest.mark.parametrize(
    "target", ["index.sqlite", "model.json", "a.csv", "日" * 66 + ".csv", ".hidden"]
)
def test_is_temporary_knows_every_name_temporary_path_gives(tmp_path: Path, target: str) -> None:
    """The predicate is checked against the generator itself, so a change to the
    temporary names cannot leave a reader (the export) matching the old ones (review of
    PR #480)."""
    here = temporary_path(tmp_path / target).name
    elsewhere: list[str] = []
    thread = threading.Thread(
        target=lambda: elsewhere.append(temporary_path(tmp_path / target).name)
    )
    thread.start()
    thread.join(timeout=10)
    assert is_temporary(here) and is_temporary(elsewhere[0])


@pytest.mark.parametrize(
    "name",
    [
        "a.json",
        ".tmp",
        ".index.sqlite.1.2.tmp",
        ".0123456789abcdef.1.2.tmp.csv",
        "x.1.2.tmp",
        "x.sqlite-journal",
        ".0123456789abcdef.1.2.tmpx",
    ],
)
def test_is_temporary_refuses_other_names(name: str) -> None:
    assert not is_temporary(name)


def test_is_temporary_knows_what_sqlite_writes_beside_a_temporary_database(
    tmp_path: Path,
) -> None:
    """Review of PR 480: a rebuild of the run index writes a SQLite database at a temporary
    name, and SQLite writes its journal (or its WAL and shared memory) beside it. Every file
    in the folder during such writes, in each journal mode, is a temporary."""
    with writes_in_progress(tmp_path) as databases:
        names = sorted(path.name for path in tmp_path.iterdir())
        assert len(names) > len(databases), "SQLite wrote files beside its databases"
        assert [name for name in names if not is_temporary(name)] == []


def test_a_folder_is_removed_whatever_its_depth_and_its_links_are_not_followed(
    tmp_path: Path,
) -> None:
    """Review of #721: ``shutil.rmtree`` raises for such a folder on Python 3.12."""
    kept = tmp_path / "kept"
    kept.mkdir()
    (kept / "theirs.txt").write_text("kept", encoding="utf-8")
    deepest = deep_folder(tmp_path / "tree", DEEP)
    (deepest / "file").write_bytes(b"x")
    (deepest / "to a folder").symlink_to(kept)
    (deepest / "to nothing").symlink_to(tmp_path / "missing")
    assert remove_tree(tmp_path / "tree")
    assert [path.name for path in tmp_path.iterdir()] == ["kept"]
    assert (kept / "theirs.txt").exists()
    assert remove_tree(tmp_path / "tree"), "nothing is left of a folder that was not there"
    (tmp_path / "link").symlink_to(kept)
    assert not remove_tree(tmp_path / "link")
    assert (kept / "theirs.txt").exists()


def test_what_cannot_be_removed_stays_and_nothing_is_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def too_deep(*_: object, **__: object) -> None:
        raise RecursionError

    def refused(*_: object, **__: object) -> None:
        raise PermissionError

    (tmp_path / "tree" / "in").mkdir(parents=True)
    (tmp_path / "tree" / "file").write_bytes(b"x")
    with monkeypatch.context() as patched:
        patched.setattr(shutil, "rmtree", too_deep)
        patched.setattr(os, "rmdir", refused)
        assert not remove_tree(tmp_path / "tree")
        assert (tmp_path / "tree" / "in").is_dir()
    monkeypatch.setattr(shutil, "rmtree", too_deep)
    assert remove_tree(tmp_path / "tree")
    assert list(tmp_path.iterdir()) == []
