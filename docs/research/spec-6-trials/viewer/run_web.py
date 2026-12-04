"""Spec 6 trial driver: runs web/run.mjs (Playwright, headless Chromium and WebKit) under
docs/research/trial_children.py, so a stop to this driver reaches node and the browsers it
launched, as one process group (review of #303). Install and build as web/package.json says.

The folder is a built copy of web/ (npm install and the esbuild bundles in it), since node
resolves Playwright from beside run.mjs.

Run: python3 run_web.py <built copy of web/> > web/output_web.txt
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import run_supervised

if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    done = run_supervised(["node", "run.mjs", str(folder)], 900.0, cwd=folder, merge_stderr=True)
    print(done.stdout, end="")
    sys.exit(0 if done.returncode == 0 else 1)
