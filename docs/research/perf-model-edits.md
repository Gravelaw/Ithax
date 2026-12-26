# How long an edit of a model takes (#590)

Measured 2026-12-26, M23a, on a 4-core cloud container (15.71 GiB of memory, Python 3.13.18,
Chromium 159, 1,280 × 800). **Status: measured; what is left is #999.**

## Question

Each edit reads the whole model, changes it, checks it, writes it and answers with all of it. Does
that hold for a Canvas that sends an edit for each drag, in each domain drawn as a graph? Should
the service keep the last load by revision, and may an answer hold the changed paths alone?

## Finding

**A drag of an item is saved in about a tenth of a second on 200 components.** From the release of
the item to "Saved", six drags, one run each:

| Model of 200 components | Median before | Median after | Largest after |
|---|---|---|---|
| Process | 116 ms | 119 ms | 126 ms |
| Stocks and flows | 65 ms | 62 ms | 122 ms |
| Agents | 79 ms | 66 ms | 180 ms |

**The two changes below halve an edit of 200 components sent by a script, save 14 to 22% of a larger
one, and hardly change a drag in the browser.**
Twenty `set_ui` edits over HTTP from Python, medians:

| Model | Edit before | Edit after | Validation before | Validation after | Answer |
|---|---|---|---|---|---|
| Process, 200 | 128 ms | 61 ms | 48 ms | 4 ms | 31 KiB |
| Stocks and flows, 200 | 88 ms | 35 ms | 48 ms | 4 ms | 16 KiB |
| Agents, 200 | 88 ms | 39 ms | 48 ms | 4 ms | 26 KiB |
| Process, 1,000 | 343 ms | 295 ms | 48 ms | 6 ms | 154 KiB |
| Process, 2,000 | 724 ms | 562 ms | 51 ms | 8 ms | 311 KiB |

- **About 40 ms of each answer was waiting.** The service's socket was not named as TCP, so
  asyncio did not turn Nagle's algorithm off, and an answer's body waited until the client had
  acknowledged its head. Python's client waits with that; the browser's times show no such wait.
- **The model that an edit starts from was checked against the schema again,** though this service
  had just saved it. That was a fifth of an edit.
- The rest is work on the whole model: of an edit of 200 blocks, the changed model's schema check,
  its loading and its meaning check are the largest parts. It grows with the model.

## Sources

- The code review of 2026-12-17, finding 6 (`docs/research/reassessment-2026-12-17/code.md`).
- CPython's `asyncio.base_events._set_nodelay`: only a socket whose `proto` is `IPPROTO_TCP`.

## Decision

- `bind_local` names its socket as TCP.
- `ModelStore` keeps the digest of each project's last saved model, and checks the file again only
  when another program changed it.
- **No cache of loads by revision.** Each edit makes a new model, which has to be loaded; the check
  after it finds that load already (`_keep`), in 4 to 8 ms. A model that loads with a warning, or a
  project with imported files, is loaded again for its check: with one warning 44 ms at 200 blocks,
  215 ms at 1,000 and 450 ms at 2,000 (measured in the review). That is left to #999.
- **The answer stays the whole model.** At 200 components it is 31 KiB or less. Changed paths alone
  would save little time, and every client would have to apply them.
- At 2,000 components an edit still takes over half a second: #999, in M23b.

## Tested

- `tests/service/test_main.py` (an accepted connection has `TCP_NODELAY`) and
  `tests/service/test_models.py` (what is checked again, and what is not).
- `pytest -m perf tests/perf/test_interface.py`, after `npm run build` in `ui/`, now measures the
  drags too (`drag_to_saved_ms`). They are figures and not gates.
