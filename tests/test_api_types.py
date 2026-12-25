"""The interface's generated API types (#250): ``ui/src/api/schema.ts`` is what
``scripts/api_types.py`` writes from the service's OpenAPI schema, so CI fails when a typed
route's response model changes without the file; and the generator turns each JSON schema
form it meets into the matching TypeScript type, refusing one it does not know."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import api_types  # noqa: E402


def test_the_checked_in_types_are_current() -> None:
    assert api_types.main(["--check"]) == 0, "run: python scripts/api_types.py"


def test_the_first_routes_are_typed() -> None:
    routes = dict(api_types.typed_routes(api_types.openapi()))
    assert {"GET /v1/system", "GET /v1/projects"} <= set(routes)
    text = api_types.OUTPUT.read_text(encoding="utf-8")
    assert '"GET /v1/system": SystemInfo;' in text
    assert '"GET /v1/projects": ProjectEntry[];' in text
    assert '  tier: "low" | "mid" | "high";' in text


def test_a_stale_file_fails_the_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    stale = tmp_path / "ui" / "schema.ts"
    stale.parent.mkdir()
    stale.write_text("export interface SystemInfo {}\n", encoding="utf-8")
    monkeypatch.setattr(api_types, "ROOT", tmp_path)
    monkeypatch.setattr(api_types, "OUTPUT", stale)
    assert api_types.main(["--check"]) == 1
    assert "ui/schema.ts is stale" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("node", "expected"),
    [
        ({"type": "string"}, "string"),
        ({"type": "integer"}, "number"),
        ({"type": "number"}, "number"),
        ({"type": "boolean"}, "boolean"),
        ({"type": "null"}, "null"),
        ({"anyOf": [{"type": "integer"}, {"type": "null"}]}, "number | null"),
        ({"type": "array", "items": {"type": "string"}}, "string[]"),
        (
            {"type": "array", "items": {"anyOf": [{"type": "string"}, {"type": "null"}]}},
            "(string | null)[]",
        ),
        (
            {
                "type": "array",
                "items": {
                    "type": "array",
                    "items": {"anyOf": [{"type": "number"}, {"type": "null"}]},
                },
            },
            "(number | null)[][]",
        ),
        ({"enum": ["low", "mid"], "type": "string"}, '"low" | "mid"'),
        ({"const": "x"}, '"x"'),
        ({"$ref": "#/components/schemas/SystemInfo"}, "SystemInfo"),
    ],
)
def test_each_schema_form_has_its_typescript_type(node: dict[str, object], expected: str) -> None:
    assert api_types.ts_type(node) == expected


def test_a_form_without_a_typescript_type_is_refused() -> None:
    with pytest.raises(ValueError, match="no TypeScript type"):
        api_types.ts_type({"type": "object", "additionalProperties": True})


def test_an_interface_marks_optional_fields_and_wraps_its_description() -> None:
    node = {
        "description": "A ``thing`` (#97). " + "word " * 30,
        "properties": {"a": {"type": "string"}, "b": {"type": "integer"}},
        "required": ["a"],
    }
    lines = api_types.interface("Thing", node)
    assert lines[0] == "/**" and lines[1].startswith(" * A `thing` (issue 97).")
    assert all(len(line) <= 100 for line in lines)
    assert lines[-3:] == ["  a: string;", "  b?: number;", "}"]
