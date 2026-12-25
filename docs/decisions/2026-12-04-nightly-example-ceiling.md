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

**Added 2026-12-24: tests that start a child process an example (#567, review of PR #719)**

Since M23h a workbook, a Parquet file and a run's table are read in a child process, about 0.3 s
each. The review measured the whole nightly run at 2,644 s of test time and, from the last runs
on GitHub, put it at 955 s on a fast night, 1,120 s on a usual one and 1,350 s on the slowest,
against the 1,200 s of `fuzz.yml`. That is 0.361, 0.424 and 0.511 s of the run for each second of
test time here. The limit stays; the ceilings go down, and the times are of the same tests here:

| Test | Examples | Test time |
|---|---|---|
| `test_no_content_makes_a_reader_raise`, the three child readers | 400 to 100 each | 341 to 73 s |
| `test_every_listed_title_is_taken_as_a_sheet`, two children an example | 500 to 100 | 322 to 64 s |
| `test_any_parquet_bytes_read_as_a_table_or_e189`, largely the same as the first | 200 to 25 | 107 to 11 s |
| the corpus of hostile files, two files and the judge's test more | | 108 to 125 s |

2,644 - 877 + 273 = 2,040 s, so about 737, 864 and 1,042 s: 158 s under the limit on the slowest
night. The three readers alone would leave 2,376 s, 1,213 s on that night. This is an estimate:
no run on GitHub has been made with it.
