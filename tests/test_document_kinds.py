"""Every loader is in the never-raises harness (#568): each function in ``src`` that decodes a
document (JSON, CSV, Parquet, a workbook, an archive, SQLite) is a reader of one of
``properties.documents.KINDS``, or is in ``NOT_FROM_OUTSIDE`` with its reason.

A use of a decoder is found by its name, called or handed on. A loader that decodes by hand
(``bytes.decode`` and its own parser) is not found: give it a kind all the same."""

import ast
from pathlib import Path

import pytest

from properties.documents import KINDS, NOT_FROM_OUTSIDE

SRC = Path(__file__).resolve().parents[1] / "src"

#: The decoders by name, however they are imported.
DECODERS = frozenset(
    {
        "read_json",
        "read_json_file",
        "read_json_object_file",
        "parse_json",
        "ParquetFile",
        "ExcelReader",
        "load_workbook",
        "ZipFile",
    }
)
#: The decoders whose own name says too little.
DOTTED = frozenset(
    {
        "json.load",
        "json.loads",
        "csv.reader",
        "csv.DictReader",
        "tarfile.open",
        "sqlite3.connect",
        "pq.read_table",
        "tomllib.load",
        "tomllib.loads",
        "pickle.load",
        "pickle.loads",
        "ElementTree.parse",
        "ElementTree.fromstring",
        "ET.parse",
        "ET.fromstring",
    }
)
#: The strict reader itself: its callers are the loaders.
READER = "ithax.strict_json"


def _decodes(node: ast.AST) -> bool:
    if isinstance(node, ast.Name):
        return node.id in DECODERS
    if isinstance(node, ast.Attribute):
        return node.attr in DECODERS or ast.unparse(node) in DOTTED
    return False


def decoding_functions(source: str) -> set[str]:
    """The functions and methods of ``source`` that use a decoder, a nested function counted
    as the outer one, and ``<module>`` for a use outside any."""
    found: set[str] = set()

    def visit(node: ast.AST, scope: tuple[str, ...], in_function: bool) -> None:
        if _decodes(node):
            found.add(".".join(scope) if in_function else "<module>")
        for child in ast.iter_child_nodes(node):
            if child in (getattr(node, "annotation", None), getattr(node, "returns", None)):
                continue  # a type, not a use
            if in_function or not isinstance(
                child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
            ):
                visit(child, scope, in_function)
            else:
                visit(child, (*scope, child.name), not isinstance(child, ast.ClassDef))

    visit(ast.parse(source), (), False)
    return found


def _found() -> set[str]:
    found: set[str] = set()
    for path in sorted(SRC.rglob("*.py")):
        module = ".".join(path.relative_to(SRC).with_suffix("").parts).removesuffix(".__init__")
        if module != READER:
            source = path.read_text(encoding="utf-8")
            found |= {f"{module}:{name}" for name in decoding_functions(source)}
    return found


def test_every_loader_is_in_the_never_raises_harness() -> None:
    readers = {reader for kind in KINDS.values() for reader in kind.readers}
    assert not readers & set(NOT_FROM_OUTSIDE)
    listed = readers | set(NOT_FROM_OUTSIDE)
    found = _found()
    assert not found - listed, (
        f"add a DocumentKind to tests/properties/documents.py for: {sorted(found - listed)}"
    )
    assert not listed - found, f"no longer a loader in src: {sorted(listed - found)}"


def test_each_exemption_has_its_reason() -> None:
    assert all(reason.strip() for reason in NOT_FROM_OUTSIDE.values())


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("def f(p):\n    return read_json_file(p)\n", {"f"}),
        ("class C:\n    def m(self, p):\n        return pq.ParquetFile(p)\n", {"C.m"}),
        ("def f(p):\n    return partial(strict_json.read_json, p)\n", {"f"}),
        ("def f():\n    def g(p):\n        return json.loads(p)\n    return g\n", {"f"}),
        ("async def f(p):\n    return csv.reader(p)\n", {"f"}),
        ("def f(p: pq.ParquetFile) -> ZipFile: ...\n", set()),
        ("SCHEMA = read_json(b'{}')\n", {"<module>"}),
        ("from ithax.strict_json import read_json\ndef f(p):\n    return p.read()\n", set()),
    ],
)
def test_a_use_of_a_decoder_is_found(source: str, expected: set[str]) -> None:
    assert decoding_functions(source) == expected
