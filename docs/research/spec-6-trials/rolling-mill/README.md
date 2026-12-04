# Rolling-mill prototype: what was run

Reference runs of the owner's PhysicRollModel prototype for `docs/research/spec-6-rolling-mill-case.md`. No prototype code is copied here; only the commands and their captured output.

- Repository: `physicrollmodel`, branch `claude/rolling-mill-stress-simulation-5kydfq`, commit `b531427b6b5b88b731b411ed8b5626c4b03baba2` (2026-12-01), Apache-2.0.
- Where: a local `git clone` of that branch into a scratch directory outside both repositories, and a Python 3.13.18 virtual environment there with the package installed (`pip install .`; the package has no dependencies).
- Date: 2026-12-03.

Commands, run from the root of the scratch clone (`$V` is the scratch venv):

```bash
$V/bin/python scripts/smoke.py
$V/bin/python -m unittest discover -s tests
$V/bin/python scripts/run_literature_study.py --out <scratch>/aa5052-rerun \
  --speed-interpretation roll_surface --strain-convention log_thickness \
  --stress-convention uniaxial --prior-log-strain 0.05
cmp <scratch>/aa5052-rerun/summary.json artifacts/aa5052/summary.json
$V/bin/python -m physicroll.limitations --check docs/limitations.md
```

`output.txt` holds the captured output, trimmed to the summary lines.
