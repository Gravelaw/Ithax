"""Set aliases, a term's ``index`` and bounds per member (format 0.4; #258, M10-30, M10-31).

Spec 1 "Indexed optimization" and "Versioning"; spec 2 "Indexed problems". The shortest
path benchmark (CLRS 3rd edition, Figure 24.6) is a flow over the nodes and their alias
``to``: each arc's flow is bounded by a table, and the balance at each node reads the flow
out of it (``flow[i,j]``) and into it (``flow[j,i]``, the term with ``index``).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.model import Model, TableRef

ROOT = Path(__file__).resolve().parents[2]
SHORTEST_PATH = ROOT / "benchmarks" / "shortest_path" / "model.json"
NODES = ("s", "t", "x", "y", "z")


def shortest_path() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(SHORTEST_PATH.read_text(encoding="utf-8"))
    return loaded


def model_of(document: dict[str, Any]) -> Model:
    result = load_document(document)
    assert result.issues == (), [issue.as_dict() for issue in result.issues]
    assert result.model is not None
    return result.model


def issues_of(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def only(document: dict[str, Any]) -> Issue:
    issues = [issue for issue in issues_of(document) if issue.severity == "error"]
    assert len(issues) == 1, [issue.as_dict() for issue in issues]
    return issues[0]


# --- loading and expansion ------------------------------------------------------------------


def test_an_alias_has_the_members_of_its_set() -> None:
    declared = model_of(shortest_path()).declared
    assert declared is not None
    assert declared.sets["to"] == declared.sets["nodes"] == NODES
    assert dict(declared.aliases) == {"to": "nodes"}


def test_a_bound_per_member_is_the_table_value_of_each_variable() -> None:
    program = model_of(shortest_path()).program
    assert program is not None
    upper = {variable.id: variable.upper for variable in program.variables}
    assert len(upper) == 25
    assert upper["flow[s,y]"] == 1 and upper["flow[s,s]"] == 0 and upper["flow[y,s]"] == 0
    assert {variable.lower for variable in program.variables} == {0}


def test_a_term_with_an_index_reads_the_variable_with_its_positions_swapped() -> None:
    program = model_of(shortest_path()).program
    assert program is not None
    balance = {constraint.id: constraint for constraint in program.constraints}
    at_t = balance["balance[t]"]
    # Out of t: flow[t,j]; into t: -flow[j,t]; flow[t,t] gets 1 - 1 = 0, which is kept.
    assert dict(at_t.linear) == {
        "flow[t,s]": 1,
        "flow[t,x]": 1,
        "flow[t,y]": 1,
        "flow[t,z]": 1,
        "flow[t,t]": 0,
        "flow[s,t]": -1,
        "flow[x,t]": -1,
        "flow[y,t]": -1,
        "flow[z,t]": -1,
    }
    assert (at_t.op, at_t.rhs) == ("==", 0)
    assert balance["balance[s]"].rhs == 1 and balance["balance[x]"].rhs == -1


def test_the_declaration_keeps_the_index_and_the_table_bound() -> None:
    declared = model_of(shortest_path()).declared
    assert declared is not None
    assert declared.variables[0].upper == TableRef("arc")
    assert [term.index for term in declared.constraints[0].terms] == [None, ("to", "nodes")]


def test_an_alias_of_an_alias_is_allowed_only_through_its_set() -> None:
    document = shortest_path()
    document["sets"]["from"] = {"alias": "to"}
    issue = only(document)
    assert (issue.code, issue.path) == ("E176", "/sets/from/alias")
    assert "'to'" in issue.message and "alias" in issue.message


def test_an_alias_of_no_set_is_e176() -> None:
    document = shortest_path()
    document["sets"]["to"] = {"alias": "cities"}
    issues = issues_of(document)
    assert ("E176", "/sets/to/alias") in [(issue.code, issue.path) for issue in issues]


def test_an_alias_set_repeats_no_member_issue() -> None:
    document = shortest_path()
    document["sets"]["nodes"] = ["s", "t", "x", "y", "z", "z"]
    codes = [(issue.code, issue.path) for issue in issues_of(document)]
    assert codes.count(("E110", "/sets/nodes/5")) == 1
    assert not [path for code, path in codes if path.startswith("/sets/to")]


@pytest.mark.parametrize(
    ("index", "code", "path"),
    [
        (["to"], "E178", "/constraints/0/terms/1/index"),  # one set for a variable over two
        (["to", "to"], "E178", "/constraints/0/terms/1/index/1"),  # a set twice, as in 'over'
        (["nodes", "places"], "E176", "/constraints/0/terms/1/index/1"),  # no such set
    ],
)
def test_a_wrong_index_is_refused(index: list[str], code: str, path: str) -> None:
    document = shortest_path()
    document["constraints"][0]["terms"][1]["index"] = index
    issue = only(document)
    assert (issue.code, issue.path) == (code, path)


def test_an_index_set_must_have_the_members_of_its_position() -> None:
    document = shortest_path()
    document["sets"]["other"] = ["a", "b"]
    document["constraints"][0]["terms"][1]["index"] = ["other", "nodes"]
    issue = only(document)
    assert (issue.code, issue.path) == ("E178", "/constraints/0/terms/1/index")
    assert "'other'" in issue.message and "'nodes'" in issue.message


def test_a_table_bound_over_a_set_the_variable_is_not_over_is_e178() -> None:
    document = shortest_path()
    document["sets"]["other"] = ["a"]
    document["tables"]["spare"] = {"over": ["other"], "values": {"a": 0}}
    document["variables"][0]["lower"] = {"$table": "spare"}
    issue = only(document)
    assert (issue.code, issue.path) == ("E178", "/variables/0/lower")
    assert "'other'" in issue.message


def test_a_table_bound_naming_no_table_is_e176() -> None:
    document = shortest_path()
    document["variables"][0]["upper"] = {"$table": "capacity"}
    issue = only(document)
    assert (issue.code, issue.path) == ("E176", "/variables/0/upper")


def test_a_lower_above_the_upper_of_one_member_is_e123_naming_it() -> None:
    document = shortest_path()
    document["variables"][0]["lower"] = 0.5  # above the 0 of every missing arc
    issue = only(document)
    assert (issue.code, issue.path) == ("E123", "/variables/0/lower")
    assert "flow[s,s]" in issue.message


# --- versions and the schema -----------------------------------------------------------------


def test_each_new_key_is_named_in_a_file_of_0_3() -> None:
    document = shortest_path()
    document["format_version"] = "0.3"
    found = {issue.path for issue in issues_of(document) if issue.code == "E100"}
    assert found == {"/sets/to", "/constraints/0/terms/1/index", "/variables/0/upper"}
    message = next(i.message for i in issues_of(document) if i.path == "/sets/to")
    assert "0.4" in message


def test_an_alias_with_another_key_fails_the_schema() -> None:
    document = shortest_path()
    document["sets"]["to"] = {"alias": "nodes", "members": ["s"]}
    assert ("E100", "/sets/to") in {(i.code, i.path) for i in issues_of(document)}


def test_an_old_file_still_loads_unchanged() -> None:
    transport = json.loads((ROOT / "benchmarks" / "transport" / "model.json").read_text("utf-8"))
    model = model_of(copy.deepcopy(transport))
    assert model.declared is not None and dict(model.declared.aliases) == {}


def test_an_index_on_a_term_naming_no_variable_adds_nothing_to_e175() -> None:
    document = shortest_path()
    document["constraints"][0]["terms"][1]["variable"] = "stream"
    issue = only(document)
    assert (issue.code, issue.path) == ("E175", "/constraints/0/terms/1/variable")


def test_a_table_coefficient_is_bound_through_the_terms_index() -> None:
    # Over [to, nodes], the table reads the term's places: the swapped term binds 'to' too.
    document = shortest_path()
    document["tables"]["back"] = {
        "over": ["to", "nodes"],
        "values": {i: dict.fromkeys(NODES, -1) for i in NODES},
    }
    document["constraints"][0]["terms"][1] = {
        "variable": "flow",
        "coefficient": {"$table": "back"},
        "index": ["to", "nodes"],
    }
    program = model_of(document).program
    assert program is not None
    assert program.constraints[1].linear["flow[s,t]"] == -1
