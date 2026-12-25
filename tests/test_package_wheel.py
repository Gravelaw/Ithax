"""The pins beside the wheel (``scripts/package_wheel.py``; #833) and their check."""

import sys
import tomllib
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import installed_pins  # noqa: E402
import package_wheel  # noqa: E402


def test_a_pin_keeps_the_extras_its_dependants_ask_for() -> None:
    """Review of PR #955: an override replaces the whole requirement, so ``pyjwt`` without
    ``crypto`` left ``cryptography`` out, and the MCP server did not start."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    pins = "anyio==4.16.0\npyjwt==2.15.1\ncolorama==0.4.6 ; sys_platform == 'win32'\n"
    kept = package_wheel.with_extras(pins, lock)
    assert kept == pins.replace("pyjwt==", "pyjwt[crypto]==")


def test_what_is_missing_or_at_another_version_is_named() -> None:
    simpy = metadata.version("simpy")
    pins = f"simpy=={simpy}\nsimpy==0.0.1\nno-such-package==1\nno-such==1 ; python_version < '3'\n"
    assert installed_pins.problems(pins) == [
        f"simpy==0.0.1: {simpy} is installed",
        "no-such-package==1: not installed",
    ]
