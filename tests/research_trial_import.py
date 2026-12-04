"""Import one research trial module as its driver would, with engines that are not installed
replaced by stubs. Run by ``tests/test_research_trials.py`` in a fresh interpreter per
trial: ``python research_trial_import.py <trial.py>``. Exits non-zero on any error raised
while importing (review of #303, eighth finding: a refactor left five CalculiX trials
calling a name their helper no longer had)."""

import ast
import importlib.abc
import importlib.machinery
import importlib.util
import sys
import types
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any


class Stub:
    """Any attribute, call or item of an engine that is not installed."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        pass

    def __getattr__(self, name: str) -> "Stub":
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return Stub()

    def __call__(self, *args: object, **kwargs: object) -> "Stub":
        return Stub()

    def __getitem__(self, key: object) -> "Stub":
        return Stub()

    def __iter__(self) -> Iterator[Any]:
        return iter(())

    def __mro_entries__(self, bases: tuple[object, ...]) -> tuple[type, ...]:
        return (object,)


class StubModule(types.ModuleType):
    __version__ = "0+stub"
    __file__ = "/nonexistent/stub/__init__.py"

    def __getattr__(self, name: str) -> Stub:
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return Stub()


def stub_module(name: str) -> StubModule:
    module = StubModule(name)
    module.__path__ = []
    return module


class SubmoduleFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """``import pkg.sub`` where ``pkg`` is a stub gives a stub too."""

    def find_spec(
        self, fullname: str, path: Sequence[str] | None, target: types.ModuleType | None = None
    ) -> importlib.machinery.ModuleSpec | None:
        parent = sys.modules.get(fullname.rpartition(".")[0])
        if isinstance(parent, StubModule):
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> types.ModuleType:
        return stub_module(spec.name)

    def exec_module(self, module: types.ModuleType) -> None:
        pass


RESEARCH = Path(__file__).resolve().parents[1] / "docs" / "research"


def own_imports(path: Path, seen: set[Path]) -> set[str]:
    """Top-level modules imported by a trial file and, through them, by every module of
    ours it reaches (beside it, or in another trial folder it puts on ``sys.path``)."""
    if path in seen or not path.exists():
        return set()
    seen.add(path)
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    for name in sorted(names):
        for found in [path.parent / f"{name}.py", *RESEARCH.rglob(f"{name}.py")]:
            names |= own_imports(found, seen)
    return names


def repository_modules(path: Path) -> set[str]:
    """Names that are our own code: every module under ``docs/research/`` (the helpers, every
    trial folder) and beside the trial. These are never stubbed, wherever ``sys.path``
    points, so a broken import of our own code fails (review of #303, ninth finding)."""
    files = [*RESEARCH.rglob("*.py"), *path.parent.rglob("*.py")]
    return {f.stem for f in files} | {f.parent.name for f in files if f.name == "__init__.py"}


def stub_missing(path: Path) -> None:
    """Stub only the names a trial imports that are neither our own code nor installed, so
    an installed library's optional imports also still fail the way it expects."""
    ours = repository_modules(path)
    for name in sorted(own_imports(path, set()) - ours):
        if importlib.util.find_spec(name) is None:
            sys.modules[name] = stub_module(name)


def main() -> None:
    path = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(path.parent))  # as running the trial from its folder would
    sys.meta_path.insert(0, SubmoduleFinder())
    stub_missing(path)
    sys.argv = [str(path)]
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)


if __name__ == "__main__":
    main()
