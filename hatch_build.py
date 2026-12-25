"""Hatch's build hook: puts the built interface, the templates and the licence list in the wheel,
under ``ithax/_share``, when ``ITHAX_WHEEL_SHARE`` is set (``scripts/package_wheel.py``; #833).

A plain build, such as the one of ``uv sync`` or of the Linux package, which puts them in a
folder of its own, stays without them: it needs no Node and no built interface."""

import os
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

#: Each part's place in the checkout and in the wheel.
PARTS = {
    "ui/dist": "ithax/_share/ui",
    "templates": "ithax/_share/templates",
    "packaging/linux/licences.json": "ithax/_share/licences.json",
}


class ShareHook(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if os.environ.get("ITHAX_WHEEL_SHARE") and version == "standard":
            build_data["force_include"].update(PARTS)
