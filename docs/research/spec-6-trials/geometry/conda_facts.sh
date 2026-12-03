#!/usr/bin/env bash
# Spec 6 trial: conda-forge facts for the geometry layers that are not on PyPI.
# Reads https://api.anaconda.org/package/conda-forge/<name>: latest version, declared licence,
# and the newest linux-64 package file with its size and upload date.
# Run: bash conda_facts.sh > output_conda_facts.txt
for p in pythonocc-core freecad occt; do
  curl -sS "https://api.anaconda.org/package/conda-forge/$p" | python3 -I -c "
import json, sys
d = json.load(sys.stdin)
fs = sorted((f for f in d.get('files', []) if f.get('attrs', {}).get('subdir') == 'linux-64'),
            key=lambda f: f.get('upload_time', ''))
f = fs[-1] if fs else {}
print('$p', d.get('latest_version'), 'license=' + str(d.get('license')), '| newest linux-64 file:',
      f.get('basename'), round(f.get('size', 0) / 1e6, 1), 'MB', f.get('upload_time', '')[:10])"
done
