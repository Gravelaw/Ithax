# A problem report is one text, made by the service and read before it is saved

## Status

Accepted, 2027-01-02, M21c (#829). Reading (reversible).

## Context

A tester could not send a useful report: no screen named the log, and its lines had no time (SWE-4).
The issue asks for one file that the user reads first, without hosts, and that is sent nowhere.

## Decision

- **Plain text, not a zip.** What is on the screen is the file, character for character. A zip would
  hold files that nobody opened.
- **The service makes all of it**, the browser's name included, which each request carries. So one
  place replaces what must not be in it, and it does so last, over the whole text.
- **Secrets go by their shape, not only by their value.** The log may hold the token of an earlier
  start or a one-time code (#832), which this service does not know. Any run of 43 or more base64url
  characters goes, except a hexadecimal digest. A log is cut at a line, since half a token has no shape.
- **A name is replaced as a whole word, in any letter case.** A user called "max" loses that word
  elsewhere in the text too; that is better than a name left in.
- **What the user named stays**: projects, models, files and a run's note. Without them the report
  says little, and the user reads them first. The text says so.
- **The id of a request is in the body of an error**, beside `issues`, as `extra` keys already are.
  A client that reads the fields it knows is not affected.
- **No MCP tool.** The report is for a person to read and hand on, and holds what is about the
  computer and not about a model. An assistant has a run's state and error through `get_run_status`.

## Consequences

- uvicorn's messages have the service's form, no longer its own.
- A name of 43 characters or more without a space or a dot is taken for a secret and replaced.
- The user's full name, where the system knows one, is not looked up; the user name is.

## Dependencies added

None.
