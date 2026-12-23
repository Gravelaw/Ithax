#!/usr/bin/env bash
# The dependency audit (#572): known vulnerabilities in what Ithax ships. It audits the Linux
# package's Python lock (pip-audit), the interface's and the shell's npm packages without the
# development ones (npm audit), and the shell's crates (cargo audit). It writes a Markdown
# report to standard output and exits 1 when a tool found something or could not run.
# .github/workflows/audit.yml runs it every week. It needs uv, npm and cargo-audit.
set -uo pipefail
cd "$(dirname "$0")/.."

PIP_AUDIT=2.10.1
#: GitHub keeps at most 65,536 characters of an issue body; four outputs share one.
MOST=14000
status=0

audit() { # audit <name> <folder> <command...>
  local name=$1 folder=$2 output found
  shift 2
  output=$(cd "$folder" && "$@" 2>&1)
  found=$?
  if [ "$found" -eq 0 ]; then
    printf '## %s: nothing found\n\n' "$name"
    return
  fi
  status=1
  printf '## %s: exit status %s\n\n```\n%s\n```\n\n' "$name" "$found" "${output:0:MOST}"
}

# --strict: without it pip-audit passes over a distribution it cannot audit, such as a release
# PyPI no longer has, and exits 0.
audit "Python, packaging/linux/requirements.lock" . \
  uv tool run "pip-audit==$PIP_AUDIT" -r packaging/linux/requirements.lock \
  --disable-pip --require-hashes --strict --progress-spinner off
audit "npm, ui" ui npm audit --omit=dev --package-lock-only
audit "npm, desktop" desktop npm audit --omit=dev --package-lock-only
audit "Rust, desktop/src-tauri/Cargo.lock" . cargo audit --file desktop/src-tauri/Cargo.lock
exit "$status"
