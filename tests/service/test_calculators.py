"""``GET /v1/calculators`` and ``POST /v1/calculators/{kind}`` (spec 3 "Endpoints"; #779)."""

import pytest
from starlette.testclient import TestClient

from ithax.calculators import CALCULATORS
from service.service_support import assert_error


def test_the_list_holds_every_calculator(client: TestClient) -> None:
    response = client.get("/v1/calculators")
    assert response.status_code == 200
    assert response.json() == [item.entry() for item in CALCULATORS.values()]


def test_each_calculator_answers_its_own_example(client: TestClient) -> None:
    for entry in client.get("/v1/calculators").json():
        response = client.post(
            f"/v1/calculators/{entry['kind']}", json={"inputs": entry["example"]}
        )
        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"kind", "answer", "citation", "issues"}
        assert (body["kind"], body["citation"]) == (entry["kind"], entry["citation"])
        assert body["issues"] == [] and set(body["answer"]) == {
            *("values", "tables", "not_shown"),
        }


def test_inputs_with_no_answer_are_issues_and_not_a_refusal(client: TestClient) -> None:
    response = client.post("/v1/calculators/spar_h", json={"inputs": {"action": {"x": 1}}})
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] is None and body["citation"]["formula"]
    assert [(item["code"], item["severity"]) for item in body["issues"]] == [("E412", "error")]
    assert body["issues"][0]["path"] == "/inputs/action/x"


@pytest.mark.parametrize(
    "inputs", ['{"action": {"\\ud800": 1}}', '{"action": {"stress": ["\\ud800"]}}']
)
def test_text_that_is_not_unicode_is_e184(inputs: str, client: TestClient) -> None:
    response = client.post(
        "/v1/calculators/spar_h",
        content=f'{{"inputs": {inputs}}}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert_error(response.json(), "E184")


def test_a_kind_that_does_not_exist_is_e185(client: TestClient) -> None:
    response = client.post("/v1/calculators/astrology", json={"inputs": {}})
    assert response.status_code == 404
    assert_error(response.json(), "E185")
    assert "'astrology'" in response.json()["error"]["message"]


def test_a_body_that_is_not_the_inputs_is_e184(client: TestClient) -> None:
    bodies: tuple[object, ...] = ({}, {"inputs": {}, "x": 1}, [])
    for body in bodies:
        response = client.post("/v1/calculators/spar_h", json=body)
        assert response.status_code == 400
        assert_error(response.json(), "E184")
