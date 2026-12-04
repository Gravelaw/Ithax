"""Project and service folder paths (spec 3 "Endpoints" notes on projects, "Discovery";
redesigned after the review of PR #34, whose three path findings were relative paths,
Windows paths without a drive, and aliases).

Every path the service admits or stores goes through ``canonical``: resolved to its real
path with ``Path.resolve``, which makes it absolute against the working folder, follows
symbolic links and Windows junctions before applying a ``..`` that comes after one, and
does not need the path to exist.
A path a client sends must first be ``fully_qualified`` by the platform's rules (on
Windows a drive and a root, or a UNC share), since ``os.path.isabs`` takes ``\\projects``
there as absolute although it names a folder on whichever drive is current.

``same_folder`` is the one test for "the same project folder": equal canonical paths, or,
when both exist, ``os.path.samefile`` (which also sees two names of one folder that
resolving leaves apart, such as a different letter case on Windows).

``projects.json`` stores canonical paths (rule 5, owner to confirm): the folder itself,
not the name a client used, so a registration survives the alias being removed.

``canonical``, ``fully_qualified`` and ``same_folder`` live in ``ithax.service_protocol``
(#245, P16), which the MCP server and the launcher import without the service; this
module re-exports them.
"""

from __future__ import annotations

from ithax.service_protocol import (
    PATH_FLAVOUR,
    canonical,
    fully_qualified,
    same_folder,
)

__all__ = ["PATH_FLAVOUR", "canonical", "fully_qualified", "same_folder"]
