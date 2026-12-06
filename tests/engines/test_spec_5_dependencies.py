"""PySD and Mesa as installed (#436; ``docs/decisions/2026-12-06-pysd-dependency.md`` and
``2026-12-06-mesa-dependency.md``).

Each check runs in a fresh interpreter with warnings as errors, so that another test's
imports or warning filters cannot hide what the engine does on its own.
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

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


def _run(code: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-W", "error", "-c", code, *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )


@pytest.mark.parametrize("name", ["odfpy", "python_calamine", "pyxlsb", "xlrd", "xlsxwriter"])
def test_pandas_excel_readers_are_not_installed(name: str) -> None:
    """PySD declares ``pandas[excel]``; ``pyproject.toml`` takes pandas without the extra."""
    assert importlib.util.find_spec(name) is None


def test_chardet_is_a_0bsd_release() -> None:
    from importlib.metadata import version

    assert int(version("chardet").split(".")[0]) >= 7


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
    bare = _run("import pysd")
    assert bare.returncode != 0
    assert "chardet.universaldetector is deprecated" in bare.stderr
    one = _run(chardet + run, str(model))
    assert one.returncode != 0
    assert "set_index is deprecated" in one.stderr
    both = _run(chardet + pandas + run, str(model))
    assert both.returncode == 0, both.stderr
    final, rows = both.stdout.split()
    # Euler at 0.5 d: 100 * 0.95^20, to rounding.
    assert float(final) == pytest.approx(100 * 0.95**20, rel=1e-12)
    assert rows == "21"


def test_mesa_imports_and_takes_a_numpy_generator() -> None:
    """Spec 5 "Agent-based models": one Mesa model per replication, its generator from
    spec 1's stream scheme. Mesa keeps the generator it is given as ``model.rng``."""
    code = (
        "import mesa, numpy; g = numpy.random.Generator(numpy.random.PCG64(1)); "
        "m = mesa.Model(rng=g); assert m.rng is g; print(mesa.__version__)"
    )
    done = _run(code)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip().startswith("3.")
