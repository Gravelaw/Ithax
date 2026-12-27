"""Delivery routes for depots, vehicles and stops, on PyVRP (M33, #627;
``docs/specs/domains/routing.md``).

- ``adapter``: the engine ``pyvrp`` of the ``routing`` domain;
- ``translate``: a model as a problem, with the ways between its places;
- ``problem``: what is asked, in base units;
- ``whole``: the same in the whole numbers PyVRP needs, rounded so that a plan that fits them fits;
- ``solver``: the one module that imports PyVRP;
- ``plan``: a plan's times, loads and cost, worked out from the problem's own numbers.
"""
