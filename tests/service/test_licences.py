"""``GET /v1/licences``: the Help screen's "Open source licences" (#89; owner decisions B4,
C7 and F4)."""

import gc
import os
import platform
from collections import Counter
from dataclasses import replace
from email.message import Message
from importlib import metadata
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine_names import ENGINE_NAMES
from ithax import __version__
from ithax.engines.registry import installed_adapters
from ithax.files import atomic_write
from ithax.service import config
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig, default_licences_file
from ithax.service.licences import (
    NOT_GIVEN,
    _installed,
    _requirements,
    authors,
    copyright_holder,
    licence_record,
    listing,
    normalise,
    runtime_distributions,
)
from ithax.strict_json import encode_json, read_json_object_file
from service.service_support import AUTH, BASE_URL

ROOT = Path(__file__).resolve().parents[2]
RECORD = ROOT / "packaging" / "linux" / "licences.json"


def _get(config: ServiceConfig) -> dict[str, Any]:
    with TestClient(create_app(config), base_url=BASE_URL, headers=AUTH) as client:
        response = client.get("/v1/licences")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def test_the_product_and_its_engines_are_listed(client: TestClient) -> None:
    body = client.get("/v1/licences").json()
    assert body["product"] == {
        "name": "Ithax",
        "licence": "AGPL-3.0-only",
        "source": "https://github.com/Gravelaw/Ithax",
        "version": __version__,
    }
    # The names come from the entry points (review of PR #509); each row is its adapter's
    # capabilities with the installed distribution's version and authors.
    rows = {row["name"]: row for row in body["engines"]}
    assert [row["name"] for row in body["engines"]] == ENGINE_NAMES
    adapters = installed_adapters()
    for name, row in rows.items():
        capabilities = adapters[name].capabilities()
        distribution = capabilities.distribution
        assert distribution is not None
        assert row == {
            "name": name,
            "version": metadata.version(distribution),
            "licence": capabilities.licence,
            "distribution": distribution,
            "authors": authors(metadata.distribution(distribution)),
        }
    assert (rows["highs"]["licence"], rows["highs"]["authors"]) == ("MIT", "HiGHS developers")
    assert rows["mesa"]["licence"] == "Apache-2.0"
    assert rows["pysd"]["licence"] == "MIT"
    assert rows["scip"]["licence"] == "Apache-2.0"
    assert rows["simpy"]["licence"] == "MIT"
    assert "Ontje" in rows["simpy"]["authors"]


def test_every_run_time_package_is_listed_with_the_recorded_licence(client: TestClient) -> None:
    body = client.get("/v1/licences").json()
    lists = read_json_object_file(RECORD)
    # The Linux package holds the first; native Windows runs on both (#833).
    record = lists["distributions"] | (lists["windows_distributions"] if os.name == "nt" else {})
    recorded = {normalise(name): entry for name, entry in record.items()}
    rows = {normalise(row["name"]): row for row in body["packages"]}
    # Every run-time requirement is in the package's licence list, so none can be shipped
    # without its licence recorded (the Linux build checks the same of what it installs).
    needed = runtime_distributions([])
    assert set(needed) <= set(recorded)
    assert set(needed) <= set(rows)
    for key, row in rows.items():
        assert row["version"] == metadata.version(row["name"])
        assert row["licence"] == recorded[key]["licence"]
        assert row["authors"] and "@" not in row["authors"]
    assert rows["numpy"]["authors"] == "Travis E. Oliphant et al."
    assert rows["alembic"]["authors"] == "Mike Bayer"
    assert [row["name"].lower() for row in body["packages"]] == sorted(
        row["name"].lower() for row in body["packages"]
    )
    assert "ithax" not in rows


def test_the_python_is_listed_with_what_the_package_python_bundles(
    client: TestClient, config: ServiceConfig, tmp_path: Path
) -> None:
    python = client.get("/v1/licences").json()["python"]
    assert python["name"] == platform.python_implementation()
    assert python["version"] == platform.python_version()
    assert python["licence"] == "PSF-2.0"
    record = read_json_object_file(RECORD)
    record["python"]["version"] = platform.python_version()
    record["crates"] = [{"name": "tauri", "version": "2.11.1", "licence": "Apache-2.0 OR MIT"}]
    path = tmp_path / "licences.json"
    atomic_write(path, encode_json(record))
    body = _get(replace(config, licences_file=path))
    assert body["python"]["bundled"][0] == {
        "name": "OpenSSL",
        "version": "3.5.9",
        "licence": "Apache-2.0",
    }
    assert body["crates"] == record["crates"]


def test_a_list_that_cannot_be_read_leaves_the_licences_to_the_metadata(
    config: ServiceConfig, tmp_path: Path
) -> None:
    path = tmp_path / "licences.json"
    atomic_write(path, b"[1, ")
    body = _get(replace(config, licences_file=path))
    rows = {normalise(row["name"]): row for row in body["packages"]}
    assert (
        rows["numpy"]["licence"]
        == metadata.metadata("numpy").get_all("License-Expression", [None])[0]
    )
    # scipy's metadata has no License-Expression.
    assert rows["scipy"]["licence"] == NOT_GIVEN
    assert body["python"]["bundled"] == [] and body["crates"] == []
    assert body["python"]["licence"] == "PSF-2.0"


def test_the_list_is_the_checkout_s_or_else_the_installed_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert default_licences_file() == RECORD
    share = tmp_path / "prefix" / "share" / "ithax"
    share.mkdir(parents=True)
    assert default_licences_file(tmp_path / "none", str(tmp_path / "prefix")) == (
        tmp_path / "none" / "packaging" / "linux" / "licences.json"
    )
    in_the_wheel = tmp_path / "ithax" / "_share"
    in_the_wheel.mkdir(parents=True)
    atomic_write(in_the_wheel / "licences.json", b"{}")
    monkeypatch.setattr(config, "_IN_THE_WHEEL", in_the_wheel)
    assert default_licences_file(tmp_path / "none", str(tmp_path / "prefix")) == (
        in_the_wheel / "licences.json"
    )
    atomic_write(share / "licences.json", b"{}")
    assert default_licences_file(tmp_path / "none", str(tmp_path / "prefix")) == (
        share / "licences.json"
    )


class _File:
    """A file of a distribution's RECORD, at ``path`` on disk."""

    def __init__(self, record: str, path: Path) -> None:
        self.record, self.path = record, path
        self.name, self.suffix = Path(record).name, Path(record).suffix

    def __str__(self) -> str:
        return self.record

    def locate(self) -> Path:
        return self.path


class _Metadata:
    """A distribution with these metadata fields, these files and these requirements."""

    def __init__(
        self,
        fields: dict[str, str],
        files: list[_File] | None = None,
        requires: list[str] | None = None,
    ) -> None:
        self.metadata = Message()
        for key, value in fields.items():
            self.metadata[key] = value
        self.files = files or []
        self.requires = requires


def test_authors_are_names_without_addresses() -> None:
    def named(**fields: str) -> str:
        data = {key.replace("_", "-"): value for key, value in fields.items()}
        return authors(_Metadata(data))  # type: ignore[arg-type]

    assert named(Author="Kirill Simonov", Author_email="xi@resolvent.net") == "Kirill Simonov"
    assert named(Author_email='"Hernan E. Grecco" <h@g.com>, Ann <a@b.c>') == (
        "Hernan E. Grecco, Ann"
    )
    assert named(Author_email="only@mail.org", Maintainer_email="Pallets <c@p.com>") == "Pallets"
    assert named(Author_email="only@mail.org") == NOT_GIVEN
    assert named() == NOT_GIVEN
    # Nested deeper than Python's reader of addresses can go (#743). The collector is off: at the
    # end of the stack it would run the finalisers of what other tests left, and those would fail.
    gc.disable()
    try:
        for nested in ("(" * 1500 + ")" * 1500, "a:" * 1500):
            assert named(Author_email=nested, Maintainer_email="Pallets <c@p.com>") == "Pallets"
    finally:
        gc.enable()


def test_a_pointer_to_a_file_gives_way_to_the_licence_s_holder() -> None:
    # et-xmlfile's metadata says "See AUTHORS.txt"; its own licence (LICENCE.rst) names
    # openpyxl, and the Python licence it also ships names the PSF, which is not its author.
    assert metadata.metadata("et-xmlfile")["Author"].startswith("See ")
    assert authors(metadata.distribution("et-xmlfile")) == "openpyxl"


def test_the_copyright_holder_of_a_licence_text() -> None:
    assert copyright_holder("MIT\n\nCopyright (c) 2010 openpyxl\n") == "openpyxl"
    assert copyright_holder("Copyright (c) 2017, Baidu Inc.") == "Baidu Inc."
    assert copyright_holder("Copyright (c) Meta Platforms, Inc.") == "Meta Platforms, Inc."
    template = "   Copyright [yyyy] [name of copyright owner]\nCopyright 2017 The ASF"
    assert copyright_holder(template) == "The ASF"
    assert copyright_holder("      copyright license to reproduce") is None
    assert copyright_holder("Copyright notice of the work") is None


def test_a_licence_file_that_cannot_be_read_or_names_no_holder_is_passed_over(
    tmp_path: Path,
) -> None:
    (tmp_path / "NOTICE").write_text("Some notice without a holder.\n", "utf-8")
    (tmp_path / "LICENSE.md").write_text("Copyright (c) 2024 The Holders\n", "utf-8")
    files = [
        _File("x-1.dist-info/LICENSE", tmp_path / "missing"),
        _File("x-1.dist-info/NOTICE", tmp_path / "NOTICE"),
        _File("x-1.dist-info/LICENSE.md", tmp_path / "LICENSE.md"),
        _File("x/LICENSE", tmp_path / "LICENSE.md"),
    ]
    found = authors(_Metadata({"Author": "See AUTHORS"}, files))  # type: ignore[arg-type]
    assert found == "The Holders"
    assert authors(_Metadata({"Author": "See AUTHORS"}, files[:2])) == "See AUTHORS"  # type: ignore[arg-type]


def test_requirements_carry_the_extras_asked_for() -> None:
    # Review of PR #203: mcp asks for pyjwt[crypto], whose cryptography applies only with
    # that extra, so the list without the licence file left cryptography out.
    requires = [
        "plain",
        "crypto-lib; extra == 'crypto'",
        "dev-lib; extra == 'dev'",
        "wanted[fast,crypto]>=1",
    ]
    fixture = _Metadata({}, requires=requires)
    assert list(_requirements(fixture, frozenset())) == [  # type: ignore[arg-type]
        ("plain", frozenset()),
        ("wanted", frozenset({"fast", "crypto"})),
    ]
    assert list(_requirements(fixture, frozenset({"crypto"}))) == [  # type: ignore[arg-type]
        ("plain", frozenset()),
        ("crypto-lib", frozenset()),
        ("wanted", frozenset({"fast", "crypto"})),
    ]
    found = runtime_distributions([])
    assert {"pyjwt", "cryptography", "cffi"} <= set(found)


def test_requirements_follow_markers_and_skip_lines_that_cannot_be_read() -> None:
    requires = ["numpy>=2", "pytest; extra == 'dev'", "not a requirement !!", "simpy"]
    found = _requirements(_Metadata({}, requires=requires), frozenset())  # type: ignore[arg-type]
    assert [name for name, _ in found] == ["numpy", "simpy"]
    assert list(_requirements(_Metadata({}), frozenset())) == []  # type: ignore[arg-type]


def test_a_listing_reads_each_distribution_s_metadata_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """#670: it was read and parsed about seven times, at each use of a name, a version or a
    field, and once more for an engine that is a package too. The next listing reads again,
    since a package can be installed between the two."""
    state = SimpleNamespace(adapters=installed_adapters())
    record = licence_record(RECORD)
    reads: Counter[str] = Counter()
    read_text = metadata.PathDistribution.read_text

    def counted(self: metadata.PathDistribution, filename: str | os.PathLike[str]) -> str | None:
        if filename == "METADATA":
            reads[str(self._path)] += 1
        return read_text(self, filename)

    monkeypatch.setattr(metadata.PathDistribution, "read_text", counted)
    first = listing(state, record)  # type: ignore[arg-type]
    assert len(reads) >= len(first["packages"]) > 0
    assert set(reads.values()) == {1}, reads.most_common(3)
    assert listing(state, record) == first  # type: ignore[arg-type]
    assert set(reads.values()) == {2}, reads.most_common(3)


def test_what_is_read_once_is_the_distribution_s_own() -> None:
    for name in ("numpy", "et-xmlfile", "mcp"):
        own, once = metadata.distribution(name), _installed(name)
        assert once is not None
        assert (once.name, once.version, once.requires) == (own.name, own.version, own.requires)
        assert once.files == own.files and once.metadata.items() == own.metadata.items()  # type: ignore[attr-defined]
        assert once.read_text("RECORD") == own.read_text("RECORD")
        assert once.locate_file("x") == own.locate_file("x")
    assert _installed("") is None


def _install(site: Path, name: str, **files: bytes | None) -> None:
    """A package ``name`` in ``site`` with these files of its ``.dist-info``."""
    folder = site / f"{name}-1.0.dist-info"
    folder.mkdir()
    for file, content in files.items():
        if content is not None:
            (folder / file).write_bytes(content)


@pytest.mark.parametrize(
    ("content", "row"),
    [
        (None, ("broken-one", NOT_GIVEN, NOT_GIVEN)),
        (b"", ("broken-one", NOT_GIVEN, NOT_GIVEN)),
        (b"Version: 1.0\nAuthor: Ann\n", ("broken-one", "1.0", "Ann")),
        (b"Name: Broken.One\nAuthor: Ann\n", ("Broken.One", NOT_GIVEN, "Ann")),
        (b"Name: Broken.One\nVersion: 1.0\nAuthor: Ren\xe9\n", ("Broken.One", "1.0", "Ren\ufffd")),
    ],
)
def test_a_package_with_broken_metadata_is_listed_with_what_it_has(
    content: bytes | None,
    row: tuple[str, str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#743: a package without a name, or with metadata that is not UTF-8, made the whole
    listing raise."""
    _install(tmp_path, "broken_one", METADATA=content)
    monkeypatch.syspath_prepend(tmp_path)
    record = {"distributions": {"Broken-One": {"licence": "MIT"}}}
    body = listing(SimpleNamespace(adapters={}), record)  # type: ignore[arg-type]
    (found,) = [item for item in body["packages"] if normalise(item["name"]) == "broken-one"]
    assert (found["name"], found["version"], found["authors"]) == row
    assert found["licence"] == "MIT"
    assert {item["name"] for item in body["packages"]} >= {"numpy", "simpy"}


@pytest.mark.parametrize("record", [b"\xff,,\n", b"x-1.0.dist-info/LICENSE,,many\n"])
def test_a_record_of_files_that_cannot_be_read_names_no_author(
    record: bytes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install(tmp_path, "broken_two", METADATA=b"Name: broken_two\n", RECORD=record)
    monkeypatch.syspath_prepend(tmp_path)
    found = _installed("broken_two")
    assert found is not None and authors(found) == NOT_GIVEN


def test_a_requirement_whose_marker_cannot_be_judged_is_passed_over() -> None:
    requires = ["numpy; python_version ~= 'x'", "simpy"]
    found = _requirements(_Metadata({}, requires=requires), frozenset())  # type: ignore[arg-type]
    assert [name for name, _ in found] == ["simpy"]


def test_a_licence_list_of_any_shape_is_answered(config: ServiceConfig, tmp_path: Path) -> None:
    # Review of PR #203: an empty distribution name made the lookup raise ValueError, and
    # the route answered 500. No content of the file may make it fail.
    path = tmp_path / "licences.json"
    records: list[dict[str, Any]] = [
        {"distributions": {"": {}}},
        {"distributions": {"": {"licence": "MIT"}, " ": 5, "numpy": None}},
        {"distributions": ["numpy"]},
        {"python": 5, "crates": [5, {"name": 1, "licence": 2}, {"name": "x"}]},
        {"python": {"licence": 7, "version": platform.python_version(), "bundled": "x"}},
    ]
    for record in records:
        atomic_write(path, encode_json(record))
        body = _get(replace(config, licences_file=path))
        assert {row["name"] for row in body["packages"]} >= {"numpy", "simpy"}
        assert all(isinstance(row["licence"], str) for row in body["packages"])
