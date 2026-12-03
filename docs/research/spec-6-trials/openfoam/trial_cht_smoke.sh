#!/bin/bash
# Spec 6 annex B smoke test: OpenFOAM 14's conjugate heat transfer tutorial
# multiRegion/CHT/coolingCylinder2D (fluid and solid regions, foamMultiRun),
# shortened to endTime 2 s. No known answer: it shows only that the
# multi-region executor runs from the Ubuntu package. Install as in trial_openfoam.py.
# Run: bash trial_cht_smoke.sh /path/to/scratch/dir > output_cht.txt
set -eu
work="$1/cht"
rm -rf "$work"
cp -r /opt/openfoam14/tutorials/multiRegion/CHT/coolingCylinder2D "$work"
cd "$work"
set +u; source /opt/openfoam14/etc/bashrc; set -u  # the bashrc reads unset variables
foamDictionary system/controlDict -entry endTime -set 2 > /dev/null
/usr/bin/time -f "Allrun: wall %e s, peak RSS of the largest child %M KB" ./Allrun 2>&1 | tail -1
echo "regions: $(ls -d constant/*/ | xargs -n1 basename | tr '\n' ' ')"
echo "regionSolvers in controlDict: $(foamDictionary system/controlDict -entry regionSolvers -value | tr -s ' \n' ' ')"
echo "time steps run: $(grep -c '^ *Time = ' log.foamMultiRun)"
grep -m2 "Solving for e" log.foamMultiRun
echo "last time: $(grep '^ *Time = ' log.foamMultiRun | tail -1 | tr -d ' ')"; tail -3 log.foamMultiRun | grep -v '^\s*$'
