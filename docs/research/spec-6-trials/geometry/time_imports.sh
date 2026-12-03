#!/usr/bin/env bash
# Spec 6 trial: import time and installed size of each geometry layer candidate.
# Each venv is a scratch venv outside the repository (Python 3.12, uv):
#   ocpnovtk: uv pip install cadquery-ocp-novtk==8.0.1.1.0
#   b123:     uv pip install build123d==0.13.0
#   cq:       uv pip install cadquery==2.8.0
#   gm:       uv pip install gmsh==4.15.2 meshio==5.3.5 pyvista==0.49.3 h5py
# Run: bash time_imports.sh <folder holding the venvs> > output_imports.txt
# Each import is timed three times in a fresh interpreter (the first run includes a cold
# file cache); "size" is du -sh of the whole venv.
set -u
V=$1
row() {
  local venv=$1 module=$2
  printf '%s import %s:' "$venv" "$module"
  for _ in 1 2 3; do
    "$V/$venv/bin/python" -c "import time; t=time.perf_counter(); import $module; print(f' {time.perf_counter()-t:.2f}', end='')"
  done
  printf ' s; venv size %s\n' "$(du -sh "$V/$venv" | cut -f1)"
}
row ocpnovtk OCP.BRepPrimAPI
row b123 build123d
row cq cadquery
row gm gmsh
