"""The canary for Mesa, held below 4 (#572; ``docs/decisions/2026-12-06-mesa-dependency.md``).

It calls Mesa alone, for what the agent engine's draw order relies on (spec 5 "Agent-based
models"): a failure here after an upgrade means every seeded agent result has moved, or that
``ithax.engines.agent.wellmixed`` frees its agents wrongly.
"""

from canaries.fresh import run_fresh


def test_mesa_imports_and_takes_a_numpy_generator() -> None:
    """Spec 5 "Agent-based models": one Mesa model per replication, its generator from
    spec 1's stream scheme. Mesa keeps the generator it is given as ``model.rng``."""
    code = (
        "import mesa, numpy; g = numpy.random.Generator(numpy.random.PCG64(1)); "
        "m = mesa.Model(rng=g); assert m.rng is g; print(mesa.__version__)"
    )
    done = run_fresh(code)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip().startswith("3.")


def test_a_model_takes_one_draw_and_its_agents_none() -> None:
    """``mesa.Model`` draws the seed of its ``random`` from the generator, once; the first
    agent's first draw is the next number."""
    code = (
        "import mesa, numpy as n; new = lambda: n.random.Generator(n.random.PCG64(1)); "
        "g, h = new(), new(); m = mesa.Model(rng=g); h.integers(n.iinfo(n.int32).max); "
        "agents = [mesa.Agent(m) for _ in range(3)]; assert g.random() == h.random(); "
        "print([a.unique_id for a in agents], len(m.agents)); agents[0].remove(); "
        "print(len(m.agents))"
    )
    done = run_fresh(code)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["[1, 2, 3] 3", "2"]
