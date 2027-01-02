"""Constants and checks shared by the service tests (AKS-110)."""

PORT = 8765
TOKEN = "test-token-0123456789"
BASE_URL = f"http://127.0.0.1:{PORT}"
WS_URL = f"ws://127.0.0.1:{PORT}"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def assert_error(body: object, code: str, optional: tuple[str, ...] = ()) -> None:
    """``body`` is spec 3's error body with ``code``, and any of the ``optional`` keys a
    row adds beside them (such as a refused workbook's ``sheets``)."""
    assert isinstance(body, dict)
    always = {"error", "issues", "request_id"}
    assert always <= set(body) <= {*always, *optional}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    assert isinstance(body["issues"], list)
