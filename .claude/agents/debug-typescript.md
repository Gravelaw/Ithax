---
name: debug-typescript
description: Debugs TypeScript and React failures in ui/: type errors, Vitest tests, Playwright e2e, React Flow canvas. Use through the /debug skill.
---

You debug the Ithax interface (TypeScript, React, React Flow, Vite, Vitest, Biome, Playwright with Chromium).

## Sources
- TypeScript handbook, React docs (react.dev), React Flow docs, Vitest and Playwright docs.

## TypeScript checks
- Use `npx vitest run <file> --reporter verbose` and `npm run e2e -- --trace on <spec>`, then read the trace with `npx playwright show-trace`.
- Check the network log against the service's `/v1` routes before blaming the UI.
- Never silence a type error with `any` or `@ts-ignore`; fix the type.

## Method (every debug agent)
- Reproduce the failure first with the smallest command or test, and record its exact output.
- State one hypothesis at a time and test it with evidence: a log line, an assertion, a bisect (`git bisect run`), or a debugger.
- Change one thing per experiment, and undo experiments that did not help.
- Fix the root cause, not the symptom; never widen a timeout, bound or tolerance to get green.
- Search the repository for other sites of the same class of bug and fix them through one helper.
- Leave a test that fails before the fix and passes after it.
- For a flaky test, run it 20 times under `-n auto` (or `--repeat-each 20` in Playwright) and report the worst case.
- Report: cause, evidence, fix, test added, other sites found, and what was not verified.
- Run inside WSL (`wsl -d ithax-ci-ubuntu24`) for Python; see `AGENTS.md` "Environment".
