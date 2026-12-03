#!/usr/bin/env bash
# Spec 6 trial: what the OCP wheels bundle, read from the installed files (no code run).
# Usage: bash inspect_ocp_wheels.sh <site-packages of a venv with cadquery-ocp-novtk 8.0.1.1.0>
#        <site-packages of a venv with cadquery-ocp 7.9.3.1.1> > output_ocp_wheels.txt
# Lists: declared licence, licence files shipped, the bundled shared libraries outside OCCT
# itself (libTK*), and the auditwheel SBOM's component list (the system packages the
# libraries were copied from when the wheel was built).
set -u
for SP in "$@"; do
  for DI in "$SP"/cadquery_ocp*-*.dist-info; do
    case "$DI" in *proxy*) continue ;; esac
    echo "== $(basename "$DI")"
    grep -E "^(Name|Version|License|Requires-Dist):" "$DI/METADATA"
    echo "licence files in the wheel: $(find "$SP/OCP" "$DI" "$SP"/cadquery_ocp*.libs -iname '*licen*' -o -iname '*copying*' | wc -l)"
    LIBS=$(ls -d "$SP"/cadquery_ocp*.libs | head -1)
    echo "bundled libraries: $(ls "$LIBS" | wc -l), of which OCCT toolkits (libTK*): $(ls "$LIBS" | grep -c '^libTK')"
    echo "non-OCCT libraries: $(ls "$LIBS" | grep -v '^libTK' | sed -E 's/-[0-9a-f]{8}\././' | tr '\n' ' ')"
    echo "auditwheel SBOM components:"
    python3 -I -c "
import json, sys
d = json.load(open(sys.argv[1]))
for c in d.get('components', [])[1:]:
    print('  ', c.get('purl'))" "$DI/sboms/auditwheel.cdx.json" | sort -u
    du -sh "$SP/OCP" "$LIBS" | sed 's/^/size /'
  done
done
