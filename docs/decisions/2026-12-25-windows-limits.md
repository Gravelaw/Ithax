# On Windows, job objects bound and end what Ithax starts

## Status

Accepted, 2026-12-25 (#833). Reading (reversible).

## Context

Ithax bounds a decoder's memory and processor time with `resource`, reads a run's memory from `/proc`, and ends
what an engine started by its process group. Native Windows has none of the three, so there a run had no
memory limit, a decode worker had no limit of its own, and a process that an engine left running stayed.

## Decision

- **A job object stands in for each of them** (`ithax.windows`, through `ctypes`, so no dependency is added).
- **The decode worker puts itself in a job first**, with a limit on the memory it commits and on its processor
  time. One that cannot be limited ends, and its request is refused. Committed memory is the nearest thing to
  Linux's data segment: past the limit an allocation is refused, which Python makes a `MemoryError`.
- **The parent holds each child in a job of its own**, which ends the child and all it started when it is told to,
  or when the parent itself ends, however that comes. A run's memory is the resident memory of the job's
  processes, compared with the run's limit as on Linux.
- **No grace for what an engine leaves running.** Windows has no signal that asks such a process to stop, so it
  is ended at once. A cancel still asks the engine first, through its token, and waits as elsewhere.
- **A rename waits, for at most 2 s, while another program has the file open** (`ithax.files.move`). Windows
  refuses to rename an open file, and virus scanners open each new one for a moment. A read of a file that is
  being replaced waits the same way (`ithax.files.open_read`), and so does a removal (`ithax.files.remove`).
- **The service can end with an assistant there.** It outlives the MCP server that started it, unless the
  assistant runs that server in a job that ends all it holds, as the MCP library for Python does; Windows lets
  no program leave such a job. Opening Ithax first avoids it.
- **Left out there:** a run on a remote host is tested on Linux only.

## Consequences

- Spec 3, "Service rules", says how the limits are set on Windows.
- The functions that call Windows run only in CI's `windows` job, so they are left out of the coverage gate, which
  Linux measures.
- macOS stays as it was: a decode worker has its limits, a run has no memory limit.

## Dependencies added

None.
