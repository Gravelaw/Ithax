"""Turn a MatCalc open database (TDB dialect) into plain TDB text that pycalphad parses.

pycalphad 0.12.0 rejects the MatCalc files as published (see output.txt): they use
REFERENCE_ELEMENT, ADD_COMPOSITION_SET and ATTACH_CONTRIBUTION, free-text phase
descriptions after '>' in PHASE commands, 'REF:xxx' after each parameter, parameter types
pycalphad does not know (HMVA, vacancy formation enthalpy) and, in mc_fe 2.062, a few
parameters with typing errors (for example 'G(G_PHASE;FE:CU:SI;0)'). This filter keeps the
standard commands for the named phases, and only parameters whose constituents are all in
the named elements. It changes no number. Dropping ATTACH_CONTRIBUTION loses MatCalc's
order-disorder split for BCC_B2 (not used here); ADD_COMPOSITION_SET only adds second
composition sets (carbonitrides), not needed for a binary calculation.
"""

import re

PARAM_TYPES = {"G", "L", "TC", "BMAGN", "NT", "THETA", "GD", "V0", "VA", "VC", "VK"}


def _parameter_wanted(text: str, phases: set[str], elements: set[str]) -> bool:
    head = re.match(r"\S+\s+(\w+)\(([^,;]+),([^;]*);", text)
    if head is None:
        return False
    kind, phase, constituents = head.group(1).upper(), head.group(2).upper(), head.group(3)
    species = {s for s in re.split(r"[:,\s]+", constituents.upper()) if s}
    return kind in PARAM_TYPES and phase in phases and species <= elements | {"VA", "*"}


def plain_tdb(path: str, phases: set[str], elements: set[str]) -> str:
    with open(path, encoding="latin-1") as fh:
        lines = [ln for ln in fh.read().splitlines() if not ln.lstrip().startswith("$")]
    out = []
    for command in " \n".join(lines).split("!"):
        words = command.split()
        if not words:
            continue
        key, text = words[0].upper(), " ".join(words)
        text = re.sub(r"REF:\S+", "", text)
        if key == "ELEMENT" and words[1].upper() in elements | {"VA", "/-"}:
            out.append(text)
        elif key == "FUNCTION":
            out.append(text)
        elif key == "TYPE_DEFINITION" and (len(words) <= 4 or words[4].upper() in phases):
            out.append(text)
        elif key == "PHASE" and words[1].upper() in phases:
            out.append(text.split(">")[0])
        elif key in {"CONSTITUENT", "CONST"} and words[1].upper() in phases:
            out.append(_restrict_constituents(text, elements))
        elif key in {"PARAMETER", "PARAM"} and _parameter_wanted(text, phases, elements):
            out.append(text)
    return "\n".join(t.strip() + " !" for t in out) + "\n"


def _restrict_constituents(text: str, elements: set[str]) -> str:
    name, _, rest = text.partition(":")
    subl = rest.rsplit(":", 1)[0].split(":")
    kept = []
    for s in subl:
        species = [
            x for x in s.replace(" ", "").split(",") if x.rstrip("%").upper() in elements | {"VA"}
        ]
        kept.append(",".join(species) if species else "VA")
    return name + ":" + ":".join(kept) + ":"
