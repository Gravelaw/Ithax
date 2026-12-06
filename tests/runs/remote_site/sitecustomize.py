"""Loaded at the start of every Python process the stand-in ``ssh`` starts (``fake_ssh.py``),
and on the private sshd's host in the ``remote`` tests: with ``ITHAX_TEST_ADAPTER`` set to
the name of a class in ``dummy_adapters``, the installed adapters also hold that class as
``dummy``, so the host's ``check`` and worker know it. ``ITHAX_TEST_VERSION`` replaces the
host's Ithax version."""

import os

if os.environ.get("ITHAX_TEST_ADAPTER") or os.environ.get("ITHAX_TEST_VERSION"):
    from types import MappingProxyType

    import dummy_adapters

    import ithax
    from ithax.engines import registry

    _installed = dict(registry.load_adapters())
    _name = os.environ.get("ITHAX_TEST_ADAPTER")
    if _name:
        _installed["dummy"] = getattr(dummy_adapters, _name)()
    registry.installed_adapters = lambda: MappingProxyType(_installed)  # type: ignore[assignment]
    ithax.__version__ = os.environ.get("ITHAX_TEST_VERSION") or ithax.__version__
