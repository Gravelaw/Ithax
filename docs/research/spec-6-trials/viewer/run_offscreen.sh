#!/usr/bin/env bash
# Spec 6 trial: which VTK render window works headless in the research container.
# Usage: bash run_offscreen.sh <venv python> > output_offscreen.txt
# System packages present (Ubuntu 24.04): libegl-mesa0, libgl1-mesa-dri, libglx-mesa0, xvfb;
# no libOSMesa. Images go to a temporary folder; nothing is written into the repository.
set -u
PY=$1
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d)
echo "vtk: $($PY -c 'import vtk; print(vtk.__version__)'); DISPLAY='${DISPLAY:-}'"
env -u DISPLAY "$PY" "$HERE/trial_offscreen.py" "$OUT" default-no-display 2>&1 | grep -v "^\s*$" | tail -1 | cut -c1-400; echo "  exit status ${PIPESTATUS[0]}"
xvfb-run -a -s "-screen 0 1024x768x24" "$PY" "$HERE/trial_offscreen.py" "$OUT" xvfb 2>&1 | grep -v "^\s*$" | tail -1 | cut -c1-400; echo "  exit status ${PIPESTATUS[0]}"
env -u DISPLAY VTK_DEFAULT_OPENGL_WINDOW=vtkEGLRenderWindow "$PY" "$HERE/trial_offscreen.py" "$OUT" egl 2>&1 | grep -v "^\s*$" | tail -1 | cut -c1-400; echo "  exit status ${PIPESTATUS[0]}"
env -u DISPLAY VTK_DEFAULT_OPENGL_WINDOW=vtkOSOpenGLRenderWindow "$PY" "$HERE/trial_offscreen.py" "$OUT" osmesa 2>&1 | grep -v "^\s*$" | tail -1 | cut -c1-400; echo "  exit status ${PIPESTATUS[0]}"
env -u DISPLAY VTK_DEFAULT_OPENGL_WINDOW=vtkEGLRenderWindow "$PY" "$HERE/trial_offscreen.py" "$OUT" payload 2>&1 | tail -5
ls -la "$OUT" | awk 'NR>1 {print "  " $5, $9}'
