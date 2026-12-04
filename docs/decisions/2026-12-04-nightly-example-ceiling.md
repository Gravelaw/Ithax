# A slow property test runs at most 2,000 examples at night

## Status

Accepted, 2026-12-04, M17 (#339, the stabilisation ticket; #340). A reading (guide rule 5);
reversible. It changes `2026-12-04-nightly-fuzz-run.md` for one kind of test only.

## Context

The first nightly fuzz run on `main` (run 47277802174) filed #340: the faulthandler timeout
(10 minutes per test) wrote every thread's stack while `test_any_licence_list_gives_a_listing`
was still running. That test was not hung. Each of its examples reads every installed
package's metadata, about 0.12 s (60 examples took 6.96 s here), and since PR #331 the nightly
profile raised its 60 examples to 20,000, about 40 minutes.

The cost is the product's, not only the test's: one `ithax.service.licences.listing` call took
131.3 ms here (the mean of 20 calls), as it reads the metadata of all 76 installed packages on
every request. For `GET /v1/licences`, which only the Licences page asks for, that is
acceptable, so the product keeps it; a cache would be a product change, for a later issue if
the page is ever slow.

## Decision

`properties.profiles.examples` takes `at_most`: in a long profile a test's count is the
profile's, but no more than `at_most` (and never less than its own). The licence-listing test
uses `examples(60, at_most=2000)`. A full nightly run of `tests/properties` on four workers
then took 296.18 s here, the licence test 247.45 s of it. Every other test still runs the
profile's 20,000.

## Consequences

A test whose examples are slow names its own ceiling, next to the reason. The 20-minute
limit on the run stays a margin and not the expected length.

## Dependencies added

None.
