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

**Added 2026-12-25: the calculators, and three of the longest tests (#891, M24's stabilisation)**

Run 51765565923 on 73cf52b was stopped at 1,200 s with 282 of its 302 tests done and no test
failed. Run 51755240016 on c10f3cf, the same morning and with two calculators instead of twelve,
had passed in 1,160.85 s, and 51665669435 the evening before in 855.82 s, on a faster machine: the
same tests took 1.3 to 1.5 times as long on the slower one. The twelve calculators took 547 s of
test time here, 34 to 89 s each. The limit stays and the ceilings go down:

| Test | Examples | Test time on the slower machine |
|---|---|---|
| `test_no_input_makes_a_calculator_raise`, each of twelve | 20,000 to 2,000 | not measured; 547 s here |
| `test_kn_decides_as_the_published_procedure` | 20,000 to 10,000 | 421 s |
| `test_a_change_at_any_place_changes_the_count_by_that_of_its_part` | 20,000 to 10,000 | 250 s |
| `test_a_batch_gives_the_model_or_the_issues_the_walk_gave` | 20,000 to 10,000 | 172 s |
