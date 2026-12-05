"""Property: NSGA-II drops a point exactly when the search would count it as a setting it
has already tried (review of PR #405: pymoo's default dropped points within 1e-16, so a
``number`` bounded 0 to 1e-20 never left its baseline).

For any population of points in pymoo's space, ``pareto`` keeps a point when its decoded
setting differs from every point kept before it, and drops it otherwise: the kept points
decode to distinct settings, and each dropped one to a kept one's."""

import numpy as np
from hypothesis import given
from hypothesis import strategies as st
from pymoo.core.population import Population

from ithax.model.model import Parameter
from ithax.runs import pareto
from ithax.runs.search import setting_codecs

PARAMETERS = [
    Parameter("tiny", "number", 0.0, 0.0, 1e-20, None),
    Parameter("huge", "number", 0.0, -1e300, 1e300, None),
    Parameter("count", "integer", 3, 1, 5, None),
]
CODECS = setting_codecs(PARAMETERS)
UNITS = st.floats(min_value=0.0, max_value=1.0)
POINTS = st.lists(st.tuples(UNITS, UNITS, st.integers(0, 4).map(float)), min_size=1, max_size=12)


def setting(point: tuple[float, ...]) -> tuple[object, ...]:
    return tuple(codec.from_unit(value) for codec, value in zip(CODECS, point, strict=True))


@given(points=POINTS)
def test_a_point_is_dropped_exactly_when_its_setting_was_kept_before(
    points: list[tuple[float, float, float]],
) -> None:
    population = Population.new("X", np.asarray(points, dtype=float))
    elimination = pareto.SameSetting(setting)
    _, kept, dropped = elimination.do(population, return_indices=True)
    kept_settings = [setting(points[index]) for index in kept]
    assert len(set(kept_settings)) == len(kept_settings)
    assert all(setting(points[index]) in kept_settings for index in dropped)
