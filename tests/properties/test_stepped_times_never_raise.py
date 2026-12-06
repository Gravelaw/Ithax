"""Property: no time in a stepped experiment makes the loader raise (#437; review of PR #456).

A stepped experiment's times are read twice, as quantities and exactly as written
(``ithax.model.units.exact_magnitude``), and the grid built from the exact values reaches a
float conversion. Two review findings of one class (a decimal exponent beyond ``Decimal``'s
range, and a length too large for a float) raised from that path; this property covers the
class: any written time, extreme exponents above all, gives a model or an issue.
"""

from typing import Any

from hypothesis import example, given, settings
from hypothesis import strategies as st

from ithax.model.loading import load_document
from ithax.model.units import exact_magnitude
from ithax.model.validation import InstalledEngine
from properties.profiles import examples

ENGINES = (
    InstalledEngine("pysd", ("system_dynamics",)),
    InstalledEngine("mesa", ("agent",)),
)

_MANTISSA = st.sampled_from(["0", "1", "1.5", "7", "0.015625", "999999999999999999999"])
_EXPONENT = st.sampled_from(
    [-(10**20), 10**20, -400, 400, -331, 331, -309, 309, 308, -324, 0]
) | st.integers(-400, 400)
_UNIT = st.sampled_from(["s", "min", "h", "d", "1/d", "m"])
TIMES = (
    st.builds(lambda m, e, u: f"{m}e{e} {u}", _MANTISSA, _EXPONENT, _UNIT)
    | st.builds(lambda m, u: f"-{m} {u}", _MANTISSA, _UNIT)
    | st.builds(lambda m, u: f"{m} {u}", _MANTISSA, _UNIT)
    | st.just(None)
)


def _document(domain: str, times: dict[str, Any]) -> dict[str, Any]:
    experiment = {"id": "base", **{key: value for key, value in times.items() if value is not None}}
    experiment.setdefault("length", "1 d")
    experiment.setdefault("time_step", "1 h")
    document: dict[str, Any] = {
        "format_version": "0.17",
        "meta": {"name": "times"},
        "domain": domain,
        "components": [],
        "experiments": [experiment],
    }
    if domain == "system_dynamics":
        document["time_unit"] = "d"
    return document


@settings(max_examples=examples(300), deadline=None)
# The two inputs of the review of PR #456.
@example("system_dynamics", {"length": "200 d", "time_step": "1e-99999999999999999999 s"})
@example("agent", {"length": "1e312 s", "time_step": "1 s"})
@example("agent", {"length": "1 s", "time_step": "0.3 s", "warmup": "1e-400 s"})
@given(
    st.sampled_from(["system_dynamics", "agent"]),
    st.fixed_dictionaries(
        {"length": TIMES, "time_step": TIMES, "record_interval": TIMES, "warmup": TIMES}
    ),
)
def test_any_times_give_a_model_or_an_issue(domain: str, times: dict[str, Any]) -> None:
    times = {"record_interval": None, "warmup": None, **times}
    if domain == "system_dynamics":
        times["warmup"] = None  # not allowed there: E100, which stops before the times
    result = load_document(_document(domain, times), engines=ENGINES)
    assert result.model is not None or result.issues
    # A stepped model that loads has its exact grid, so its step checks ran (review of
    # PR #456: an unreadable warm-up once skipped them).
    if result.model is not None:
        assert all(experiment.grid is not None for experiment in result.model.experiments)


@given(TIMES.filter(lambda text: text is not None))
def test_an_exact_time_is_none_or_a_finite_float(text: str) -> None:
    exact = exact_magnitude(text)
    if exact is not None:
        assert abs(float(exact)) < float("inf")
