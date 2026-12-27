# Specs of the domains

One file for each domain added after spec 5, `<domain>.md` (#604). Specs 1 to 4 hold what every domain shares.

## What a domain's spec says

- The problem it solves, and what it leaves out.
- Its model file: which top-level keys, its component types with their settings, ports and measures.
- Its engine: the package, its licence record in `docs/decisions/`, and how the method is chosen.
- Its results, and what the summary shows.
- Its issue codes.
- Its benchmarks, each with a published answer.
- Its acceptance rows, tagged with the milestone.

## What a new domain adds

1. A module `src/ithax/model/domains/<domain>.py` with one `DOMAIN` (`ithax.model.domain.Domain`), and a line in group `ithax.domains` of `pyproject.toml`.
   A package outside Ithax names its own module the same way.
2. An adapter `src/ithax/engines/<engine>/`, and a line in group `ithax.engines`.
   One that advances in fixed steps extends `SteppedAdapter` (`ithax.engines.stepped_adapter`), which holds the setup, the files of a run and the summary.
3. A notation in `ui/src/canvas/notations/registry.ts` when the Canvas is to draw it.
   Without one, its models open as the outline, and "New empty project" offers it by its words.
4. Its benchmarks, tests, a template and its spec here.

For a domain of Ithax's own, add its name to `PRODUCT_DOMAINS` too, so that no extension can take it.
A key of the model file that no domain has yet is a change of the format (spec 1 "Versioning").
Two domains cannot have a component type of the same name.
A domain of another package cannot have `connections`, and cannot be a program of variables and limits (spec 1 "Domains").
A domain whose models are solved once has `experiments=None`; its adapter is given no experiment and gives its answer as `Results.solution`.

`tests/engines/tank_domain.py.txt` is a whole domain and its engine in one file: `tests/engines/test_domain_extension.py` installs it as another package would, then loads, checks, edits and runs a model of it and reads the results through the service.
`tests/engines/depot_domain.py.txt` is one that is solved once.
