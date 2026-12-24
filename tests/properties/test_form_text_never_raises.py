"""Property: no text in a multipart upload makes the service raise (#480, #260; P6).

Multipart text does not pass through the JSON reader's Unicode checks, so any ``str`` can
reach the service: a lone surrogate (a part sent with a charset such as UTF-7), a control
character, a long value. The name validator, the form text check and the upload route
answer each with an issue or take the value; none raises, and the route never answers 500.
``st.text()`` leaves surrogates out (and ``st.characters`` gives one rarely, even when told
to include them), so the text here mixes any character with lone surrogates.
"""

import json
import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
from starlette.testclient import TestClient

from ithax.model.data_files import DELIMITERS, ENCODINGS, file_name_problem
from ithax.service.app import create_app
from ithax.service.config import ServiceConfig
from ithax.service.errors import ServiceError
from ithax.service.form_text import form_text
from ithax.service.hardware import Hardware
from properties.last_input import keep
from properties.profiles import examples

TOKEN = "form-token"
BASE_URL = "http://127.0.0.1:8768"
#: Any text, lone surrogates mixed in (U+D800 to U+DFFF).
CHARACTERS = st.one_of(st.characters(), st.integers(0xD800, 0xDFFF).map(chr))
TEXT = st.lists(CHARACTERS, max_size=40).map("".join)
NAMES = st.one_of(TEXT, TEXT.map(lambda text: text + ".csv"))


@given(NAMES)
def test_any_name_is_accepted_or_has_a_problem(name: str) -> None:
    problem = file_name_problem(name)
    assert problem is None or problem


@given(TEXT, st.integers(0, 50), st.lists(CHARACTERS, max_size=3).map("".join))
def test_any_part_text_is_taken_or_e184(value: str, length: int, controls: str) -> None:
    try:
        assert form_text("part", value, max_length=length, controls=controls) == value
    except ServiceError as error:
        assert error.code == "E184"
        assert [issue.path for issue in error.issues] == ["/part"]


def _utf7(text: str) -> bytes:
    """``text`` as UTF-7 bytes, which decode back to it, lone surrogates included."""
    return text.encode("utf-7", "surrogatepass")


def test_any_upload_text_gives_an_answer_not_a_500() -> None:
    with tempfile.TemporaryDirectory() as folder:
        config = ServiceConfig(
            config_dir=Path(folder) / "config",
            data_dir=Path(folder) / "data",
            port=8768,
            token=TOKEN,
            hardware=Hardware(cores=2, memory=4 * 1024**3, graphics=()),
        )
        headers = {"Authorization": f"Bearer {TOKEN}"}
        with TestClient(create_app(config), base_url=BASE_URL, headers=headers) as client:
            pid = client.post("/v1/projects", json={"name": "Form"}).json()["id"]
            _any_upload(client, pid)


#: The upload's text parts, each any text or a value its list takes (#260).
TEXT_PARTS = st.dictionaries(
    st.sampled_from(["units", "encoding", "delimiter", "sheet"]),
    st.one_of(TEXT, st.sampled_from([*ENCODINGS, *DELIMITERS, '{"x": "s"}', "Sheet1"])),
)


def _any_upload(client: TestClient, pid: str) -> None:
    @settings(max_examples=examples(50, at_most=200), deadline=None)
    @given(NAMES, TEXT_PARTS, st.lists(CHARACTERS, max_size=8).map("".join))
    def upload(name: str, texts: dict[str, str], extra: str) -> None:
        keep((name, texts, extra))
        parts = [
            b'Content-Disposition: form-data; name="file"; filename="'
            + _utf7(name.replace('"', "").replace("\\", ""))
            + b'"\r\nContent-Type: text/csv\r\n\r\nx\n1\n'
        ]
        for part_name, text in texts.items():
            head = f'Content-Disposition: form-data; name="{part_name}"\r\n\r\n'.encode()
            parts.append(head + _utf7(text))
        if extra:
            name_bytes = _utf7(extra.replace('"', ""))
            parts.append(b'Content-Disposition: form-data; name="' + name_bytes + b'"\r\n\r\nv')
        body = b"".join(b"--XyZ\r\n" + part + b"\r\n" for part in parts) + b"--XyZ--\r\n"
        response = client.post(
            f"/v1/projects/{pid}/data",
            content=body,
            headers={"Content-Type": "multipart/form-data; charset=utf-7; boundary=XyZ"},
        )
        assert response.status_code in (200, 400), response.text
        if response.status_code == 400:
            assert json.loads(response.text)["error"]["code"] in ("E184", "E189")

    upload()
