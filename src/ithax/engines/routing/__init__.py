"""Delivery routes for depots, vehicles and stops, on PyVRP (M33, #627;
``docs/specs/domains/routing.md``).

The solving core alone. The ``routing`` domain that a model file names needs M35 (#604), so no
entry point registers an adapter yet, and nothing here can be reached from the interface, the
API or MCP.

- ``problem``: what is asked, in base units;
- ``whole``: the same in the whole numbers PyVRP needs, rounded so that a plan that fits them fits;
- ``solver``: the one module that imports PyVRP;
- ``plan``: a plan's times, loads and cost, worked out from the problem's own numbers.
"""
