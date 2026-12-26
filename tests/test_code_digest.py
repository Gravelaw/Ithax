"""The digest of Ithax's own code (#1019)."""

import sys
from pathlib import Path

import pytest

from ithax.code_digest import PACKAGES, code_sha256


def package(folder: Path, files: dict[str, bytes]) -> str:
    for name, content in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return code_sha256(folder)


def test_the_digest_is_that_of_the_code_and_not_of_where_or_how_it_is_stored(
    tmp_path: Path,
) -> None:
    files = {"__init__.py": b"", "runs/a.py": b"one = 1\ntwo = 2\n"}
    first = package(tmp_path / "linux", files)
    windows = {name: content.replace(b"\n", b"\r\n") for name, content in files.items()}
    other = {"notes.txt": b"x", "runs/__pycache__/a.cpython-312.pyc": b"x"}
    assert package(tmp_path / "windows", windows | other) == first
    assert len(first) == 64


def test_the_digest_changes_with_any_file_its_name_or_its_folder(tmp_path: Path) -> None:
    found = [
        package(tmp_path / str(index), files)
        for index, files in enumerate(
            [
                {"a.py": b"1", "b.py": b"2"},
                {"a.py": b"1", "b.py": b"3"},
                {"a.py": b"1", "c.py": b"2"},
                {"a.py": b"1", "b/b.py": b"2"},
                {"a.py": b"1"},
                {"a.py": b"12", "b.py": b""},
            ]
        )
    ]
    assert len(set(found)) == len(found)


def test_the_installed_package_has_one(tmp_path: Path) -> None:
    assert code_sha256() == code_sha256() != package(tmp_path, {})


def test_the_driver_of_scip_counts_as_ithax_s_code(tmp_path: Path) -> None:
    """It solves programs in a process of its own and ships in the same wheel."""
    assert [folder.name for folder in PACKAGES] == ["ithax", "ithax_scip_driver"]
    assert all((folder / "__init__.py").is_file() for folder in PACKAGES)
    alone = package(tmp_path / "ithax", {"a.py": b"1"})
    first = tmp_path / "driver"
    package(first, {"b.py": b"2"})
    both = code_sha256(tmp_path / "ithax", first)
    (first / "b.py").write_bytes(b"3")
    assert len({alone, both, code_sha256(tmp_path / "ithax", first)}) == 3


@pytest.mark.skipif(sys.platform == "win32", reason="a link needs a privilege on Windows")
def test_a_link_to_nothing_is_no_code(tmp_path: Path) -> None:
    """Emacs leaves ``.#a.py`` beside a file that is being edited."""
    first = package(tmp_path, {"a.py": b"1"})
    (tmp_path / ".#a.py").symlink_to("someone@host.1234")
    assert code_sha256(tmp_path) == first
