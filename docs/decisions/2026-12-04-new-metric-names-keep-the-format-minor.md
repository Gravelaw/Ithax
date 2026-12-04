# A new metric name keeps the format minor

## Status

Accepted, 2026-12-04, M19. Reading (reversible), made while building `<store>.queue_length`
(#255).

## Context

#255 adds `<store>.queue_length.mean` and `<store>.queue_length.max` to the metrics a model
may name in an objective or a constraint. Spec 1 "Versioning" raises the format minor for a
new key (0.2's indexed keys) or a new kind of value (0.3's rate units), so that an older
reader reports E100 with a hint instead of misreading the file. A metric name is neither: it
is a string value checked against spec 2 "Statistic definitions" (E174). An older reader
already reports an unknown metric as E174, which names the metric.

## Decision

A metric that spec 2 adds to an existing block type does not raise the format minor. The
spec 2 change and its dated line record it. A new key, setting, block type or kind of value
still raises it.

## Consequences

- Files that name `<store>.queue_length` keep their `format_version`; a reader from before
  #255 reports E174 for them.
- The M19 format additions that add keys (#352 to #358) raise the minor as "Versioning" says.

## Dependencies added

None.
