"""The SCIP driver: a separate program that solves one nonlinear or mixed-integer nonlinear
program with SCIP through PySCIPOpt (#348; spec 1 "Engine licence rule").

MIT-licensed apart from Ithax (``LICENSE`` in this directory), so that it may load SCIP's
bundled Ipopt (EPL-2.0) and MUMPS (CeCILL-C) beside it. It imports nothing from ``ithax``
and talks to Ithax only through two files: ``python -m ithax_scip_driver <input> <output>``.
The imports it may make are ``ALLOWED_IMPORTS`` in ``tests/engines/nonlinear/
test_driver_form.py``, which also checks the licence file.
"""
