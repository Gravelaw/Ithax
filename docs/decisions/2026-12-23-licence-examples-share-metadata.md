# The licence listing's property test reads installed metadata once

## Status

Accepted, 2026-12-23, M23h (#667). Reading (guide rule 5); reversible. It adds to
`2026-12-04-nightly-example-ceiling.md`, whose ceiling of 2,000 examples stays.

## Context

The nightly fuzz run 51304940687 passed the 10-minute limit for one test and was stopped at 20
minutes. Its stack is cut off in `email/feedparser.py`, which only
`test_any_licence_list_gives_a_listing` reaches at volume: with 60 examples it parsed package
metadata 33,660 times, and no other property test more than 4 times. Runs that passed on
2026-12-18 (50268140540) and 2026-12-22 (51031841167), before #660, passed the same limit with
that test named in the stack.

One `listing` call parses 561 metadata files for 81 packages, because `importlib.metadata`
parses again at each use of `Distribution.metadata`. 60 examples took 20.81 s in WSL, so 2,000
take about 690 s; on 2026-12-04 they took 247 s.

## Decision

The test's examples share one read of each installed package's metadata, which no example
changes. Each name an example gives is still looked up by the product's own `_installed`. The
example count and every time limit stay. The nightly log names its ten slowest tests.

## Consequences

60 examples take 2.11 s. The nightly profile on two workers in WSL gave `54 passed in 1672.41s`,
this test 159.34 s of it, and the slowest, `test_kn_decides_as_the_published_procedure`,
303.38 s. `GET /v1/licences` still parses the metadata again on each request; caching it there
is a product change with its own issue.

## Dependencies added

None.
