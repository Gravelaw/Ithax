"""The canary for PySD, pinned at 3.14.3 (#572; ``docs/decisions/2026-12-06-pysd-dependency.md``).

It calls PySD alone, for what the adapter relies on and a release may change: the two warnings
it filters, and how deep an expression PySD takes. A failure here after an upgrade says which
of them changed: ``KNOWN_WARNINGS`` in ``ithax.engines.system_dynamics.adapter``, or
``MAX_DEPTH`` in ``ithax.model.sd_expressions`` and ``TOO_DEEP`` in ``checked``.
"""

from pathlib import Path

import pytest

from canaries.fresh import run_fresh

# A one-stock model in XMILE 1.0: a level that drains at 10% a day from 100.
_DECAY = """<?xml version="1.0" encoding="utf-8"?>
<xmile version="1.0" xmlns="http://docs.oasis-open.org/xmile/ns/XMILE/v1.0">
  <header><vendor>Ithax</vendor><product version="0">Ithax</product></header>
  <sim_specs method="Euler" time_units="d">
    <start>0</start><stop>10</stop><dt>0.5</dt>
  </sim_specs>
  <model><variables>
    <stock name="c_level"><eqn>100</eqn><outflow>c_drain</outflow></stock>
    <flow name="c_drain"><eqn>0.1 * c_level</eqn></flow>
  </variables></model>
</xmile>
"""


def test_pysd_raises_exactly_its_two_known_warnings(tmp_path: Path) -> None:
    """With warnings as errors, importing PySD fails on chardet's deprecation; with that
    one filtered, a run fails on pandas's ``set_index(inplace=...)`` deprecation; with both
    filtered, it runs. Spec 5 "System dynamics" names these two (#278)."""
    model = tmp_path / "decay.xmile"
    model.write_text(_DECAY, encoding="utf-8")
    chardet = (
        "import warnings; warnings.filterwarnings('ignore', "
        "message='chardet.universaldetector is deprecated', category=DeprecationWarning); "
    )
    pandas = (
        "warnings.filterwarnings('ignore', "
        "message='The inplace keyword in DataFrame.set_index is deprecated', "
        "category=DeprecationWarning); "
    )
    run = (
        "import sys, pysd; m = pysd.read_xmile(sys.argv[1]); "
        "out = m.run(time_step=0.5, saveper=0.5, return_columns=['c_level']); "
        "print(repr(float(out['c_level'].iloc[-1])), len(out))"
    )
    bare = run_fresh("import pysd")
    assert bare.returncode != 0
    assert "chardet.universaldetector is deprecated" in bare.stderr
    one = run_fresh(chardet + run, str(model))
    assert one.returncode != 0
    assert "set_index is deprecated" in one.stderr
    both = run_fresh(chardet + pandas + run, str(model))
    assert both.returncode == 0, both.stderr
    final, rows = both.stdout.split()
    # Euler at 0.5 d: 100 * 0.95^20, to rounding.
    assert float(final) == pytest.approx(100 * 0.95**20, rel=1e-12)
    assert rows == "21"


def test_pysd_takes_32_nested_calls_and_refuses_too_much_with_a_recursion_error(
    tmp_path: Path,
) -> None:
    """32 is ``MAX_DEPTH``; PySD 3.14.3 took 36 nested calls and refused 38. The adapter turns
    ``RecursionError`` into an issue (E411), so another exception would be an engine crash."""
    code = (
        "import sys, warnings; warnings.simplefilter('ignore'); import pysd\n"
        "for name in sys.argv[1:]:\n"
        "    try: print(float(pysd.read_xmile(name).run()['c_level'].iloc[-1]))\n"
        "    except Exception as problem: print(type(problem).__name__)\n"
    )
    equations = {
        "bound": "abs(" * 32 + "c_level" + ")" * 32,
        "deep": "abs(" * 64 + "c_level" + ")" * 64,
        "long": " + ".join(["1"] * 10_000),
    }
    files = []
    for name, equation in equations.items():
        files.append(tmp_path / f"{name}.xmile")
        files[-1].write_text(_DECAY.replace("0.1 * c_level", equation), encoding="utf-8")
    done = run_fresh(code, *map(str, files))
    assert done.returncode == 0, done.stderr
    # The level drains by all of itself a day, in 20 steps of half a day.
    assert done.stdout.split() == [str(100 * 0.5**20), "RecursionError", "RecursionError"]
