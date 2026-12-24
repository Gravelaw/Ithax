# `@types/node` stays on the Node the interface runs on, and pdf.js 6 reads the PDFs in the tests

## Status

Accepted, 2026-12-24, M23h. Readings (reversible), for #707 and #705.

## Context

The monthly dependency update (#682) proposed `@types/node` 26.6.12 and `pdfjs-dist` 6.5.438 and
left both out. CI runs Node 22, so types for Node 26 would let the build scripts and tests use
functions that Node 22 does not have, and nothing would say so before they ran. `pdfjs-dist` 6
has no `PDFDocumentProxy.destroy`, which two tests' readers called.

## Decision

- **`@types/node` stays on 22** (#707's recommended option). `.github/dependabot.yml` ignores 23
  and later, as it does Mesa 4. Updates within 22 still come. The entry moves in the change that
  moves CI, `engines` and the types to a later Node together; `tests/test_audit.py` checks that they agree.
- **`pdfjs-dist` goes to 6.5.438.** `ui/src/test/readPdf.ts` is the one reader for the component
  and the end-to-end tests. It releases the document with the loading task's `destroy`, also when
  the PDF cannot be read.
- **The interface asks for Node 22.13** or later, not 22.12: `pdfjs-dist` 6 needs it. Only the
  tests use it, but `npm ci` installs it for every developer.

## Consequences

`pdfjs-dist` 6 takes the `@napi-rs/canvas` 1.0 that jsdom already brings, so the 0.1 copy and its
builds leave the lock file.

## Dependencies added

None. `pdfjs-dist` 6.5.438 is Apache-2.0, as 5.4.624 was, and is not shipped.
