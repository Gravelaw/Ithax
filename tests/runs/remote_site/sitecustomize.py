"""Loaded at the start of every Python process the stand-in ``ssh`` starts (``fake_ssh.py``),
and on the private sshd's host in the ``remote`` tests: with ``ITHAX_TEST_ADAPTER`` set to
the name of a class in ``dummy_adapters``, the installed adapters also hold that class as
``dummy``, so the host's ``check`` and worker know it. ``ITHAX_TEST_VERSION`` replaces the
host's Ithax version. With ``ITHAX_TEST_ONLY_DUMMY`` the host has no other engine.

The real adapters are loaded only when something other than ``dummy`` is asked for: a host
starts three or four processes a run, and importing every engine in each was most of the
remote tests' time (#574). For the same reason ``remote_host``'s ``run``, ``send`` and
``remove``, which ask for no engine, load nothing here."""

import os
import sys

#: ``python -m ithax.runs.remote_host <command> ...``, as the command line was typed.
_words = sys.orig_argv[1:4]
_no_engine = _words[:2] == ["-m", "ithax.runs.remote_host"] and _words[2:] != ["check"]

if not _no_engine and (
    os.environ.get("ITHAX_TEST_ADAPTER") or os.environ.get("ITHAX_TEST_VERSION")
):
    from collections.abc import Iterator, Mapping

    import ithax
    from ithax.engines import registry
    from ithax.engines.adapter import EngineAdapter

    _discover = registry.installed_adapters
    _name = os.environ.get("ITHAX_TEST_ADAPTER")

    def _real() -> Mapping[str, EngineAdapter]:
        return {} if os.environ.get("ITHAX_TEST_ONLY_DUMMY") else _discover()

    class _Installed(Mapping[str, EngineAdapter]):
        """The installed adapters and the test's ``dummy``, each loaded when asked for."""

        def __getitem__(self, name: str) -> EngineAdapter:
            if name == "dummy" and _name:
                import dummy_adapters

                adapter: EngineAdapter = getattr(dummy_adapters, _name)()
                return adapter
            return _real()[name]

        def __iter__(self) -> Iterator[str]:
            return iter(sorted({*_real(), *(["dummy"] if _name else [])}))

        def __len__(self) -> int:
            return len(list(iter(self)))

    _installed = _Installed()
    registry.installed_adapters = lambda: _installed  # type: ignore[assignment]
    ithax.__version__ = os.environ.get("ITHAX_TEST_VERSION") or ithax.__version__
