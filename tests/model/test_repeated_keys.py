"""The E100 issues of a key written twice in a model file (#570): the first are named and the
rest counted, so the answer is bounded whatever the file holds (review of PR #688)."""

import json
import tracemalloc

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_text
from ithax.model.loading.reading import MAX_REPEATED_LISTED, MAX_REPEATED_TEXT


def repeated(count: int, name: str = "a") -> str:
    """An object with ``count`` keys, each written twice."""
    return "{" + ",".join(f'"{name}{n}":0,"{name}{n}":0' for n in range(count)) + "}"


def issues(text: str) -> tuple[Issue, ...]:
    result = load_text(text)
    assert result.model is None
    assert {issue.code for issue in result.issues} == {"E100"}
    return result.issues


def answer_size(found: tuple[Issue, ...]) -> int:
    return len(json.dumps([issue.as_dict() for issue in found]))


def test_every_repeated_key_is_named_up_to_the_limit() -> None:
    found = issues(repeated(MAX_REPEATED_LISTED))
    assert [issue.path for issue in found] == [f"/a{n}" for n in range(MAX_REPEATED_LISTED)]


@pytest.mark.parametrize(
    ("more", "words"), [(1, "1 more key is"), (1234, "1234 more keys are")], ids=["one", "many"]
)
def test_the_keys_past_the_limit_are_counted_and_not_named(more: int, words: str) -> None:
    *named, rest = issues(repeated(MAX_REPEATED_LISTED + more))
    assert [issue.path for issue in named] == [f"/a{n}" for n in range(MAX_REPEATED_LISTED)]
    assert rest.path == ""
    assert words in rest.message


@pytest.mark.parametrize("levels", [1, 40])
def test_many_repeated_keys_under_long_keys_give_a_bounded_answer(levels: int) -> None:
    """Each path held the long key in full: 237 KB gave an answer of 381 MiB."""
    sizes = []
    for count in (500, 2000):
        long = "K" * (100 * count // levels)
        text = f'{{"{long}":' * levels + repeated(count) + "}" * levels
        tracemalloc.start()
        try:
            found = issues(text)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert peak < 20 * len(text) + 2**20
        sizes.append(answer_size(found))
        listed = len(found) - 1
        assert f"{count - listed} more key" in found[-1].message or listed == 0
    assert max(sizes) < 2 * MAX_REPEATED_TEXT + 1000 * MAX_REPEATED_LISTED


def test_a_place_too_long_to_name_is_counted_with_the_file_as_its_place() -> None:
    long = "K" * MAX_REPEATED_TEXT
    for text, words in (
        (f'{{"{long}": 1, "{long}": 2}}', "A key is written more than once"),
        (f'{{"{long}": {repeated(3)}}}', "3 keys are written more than once"),
    ):
        (found,) = issues(text)
        assert found.path == ""
        assert words in found.message
        assert answer_size((found,)) < 1000


def test_a_short_place_after_one_too_long_is_not_said_to_be_too_long() -> None:
    """Review of #688: the message said that every place was too long to show."""
    long = "K" * MAX_REPEATED_TEXT
    (found,) = issues(f'{{"{long}": 1, "{long}": 2, "parameters": {{}}, "parameters": {{}}}}')
    assert found.message == (
        "2 keys are written more than once in the same object. "
        "The place of the first is too long to show here."
    )
    assert "check the file again" in found.hint
