#!/usr/bin/env bash
# Run trial_taylor.py with a starter built from source against the open reader
# (OpenCourant's reader/ tree) instead of Siemens's proprietary libhm_reader.
#
# Build (Ubuntu 24.04: gfortran, g++, cmake; about 8 min for the reader on 4 cores,
# longer for the starter):
#   git clone --depth 1 https://github.com/OpenCourant/opencourant oc
#   cd oc/starter && ./build_script.sh -arch=linux64_gf -release -open_reader -nt=4
#   # The link fails with four undefined cpp_* reader functions unless the
#   # compatibility options documented in starter/CMakeLists.txt are on:
#   cd cbuild_starter_linux64_gf && cmake -DHM_READER_LEGACY_INCLUDE_API=ON \
#       -DHM_READER_LEGACY_PART_API=ON -DHM_READER_NO_RBODIES_FROM_RIGID_PARTS=ON . && make -j4
#   cp starter_linux64_gf ../../exec/
#   # gives oc/exec/starter_linux64_gf and oc/exec/libopen_reader_linux64.so
#
# Usage:
#   bash run_open_reader.sh <release tree OpenCourant/> <source clone oc/> <empty workdir> > output_open_reader.txt
#
# The script copies the release tree, replaces the starter, removes the proprietary
# reader library, puts the open reader in its place on LD_LIBRARY_PATH, prints the
# starter's dynamic dependencies, then runs the same four cases as trial_taylor.py.
set -euo pipefail
release=$(cd "$1" && pwd)
src=$(cd "$2" && pwd)
work=$3
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$work"
tree="$work/OpenCourant-open-reader"
cp -r "$release" "$tree"
cp "$src/exec/starter_linux64_gf" "$tree/exec/starter_linux64_gf"
rm -f "$tree"/extlib/hm_reader/linux64/libhm_reader_linux64.so
cp "$src/exec/libopen_reader_linux64.so" "$tree/extlib/hm_reader/linux64/"
echo "starter commit: $(git -C "$src" rev-parse HEAD)"
echo "starter NEEDED:"
readelf -d "$tree/exec/starter_linux64_gf" | awk '/NEEDED/ {print "  " $NF}'
echo "proprietary reader present: $(ls "$tree"/extlib/hm_reader/linux64/libhm_reader* 2>/dev/null | wc -l) file(s)"
OPENCOURANT_PATH="$tree" python3 -I "$here/trial_taylor.py" "$work/runs"
# If the starter failed, show where (needs gdb): rerun the first deck under gdb.
first="$work/runs/elastic"
if ! grep -q "NORMAL TERMINATION" "$first/ELASTIC_0000.out" 2>/dev/null; then
  echo
  echo "starter listing, error lines:"
  grep -A1 "ERROR ID" "$first/ELASTIC_0000.out" | head -4
  echo "gdb backtrace of the starter on the elastic deck:"
  (cd "$first" && RAD_CFG_PATH="$tree/hm_cfg_files" LD_LIBRARY_PATH="$tree/extlib/hm_reader/linux64" \
     OMP_STACKSIZE=400m gdb -q -batch -ex run -ex bt --args "$tree/exec/starter_linux64_gf" \
     -i ELASTIC_0000.rad -np 1 2>&1 | grep -E "signal|^#" | sed -E 's/ \(\) from .*//; s/std::__cxx11::basic_string<[^)]*>/std::string/g' | head -8)
fi
