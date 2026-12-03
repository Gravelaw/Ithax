#!/usr/bin/env bash
# Spec 6 trial: licences of what the vtk 9.7.2 wheel bundles.
# Usage: bash vtk_licences.sh <site-packages with vtk 9.7.2> > output_vtk_licences.txt
# 1. The wheel's own licence files and declared licence (installed copy).
# 2. The third-party libraries compiled into the wheel (vtkmodules/libvtk<lowercase>.so).
# 3. For each VTK ThirdParty module, the SPDX identifier VTK's own CMakeLists.txt declares at
#    tag v9.7.2 (raw.githubusercontent.com/Kitware/VTK/v9.7.2/ThirdParty/<name>/CMakeLists.txt).
set -u
SP=$1
DI=$(ls -d "$SP"/vtk-*.dist-info)
echo "== $(basename "$DI")"
grep -E "^(License|License-File|Classifier: License)" "$DI/METADATA"
echo "licence files: $(cd "$DI" && find . -type f -path '*licen*')"
echo "first line of licences/LICENSE: $(sed -n 4p "$DI/licenses/LICENSE" | sed 's/^ *//')"
echo "== bundled third-party libraries"
ls "$SP/vtkmodules" | grep -E '^libvtk[a-z0-9_]' | sed -E 's/^libvtk//; s/\.so.*//' | tr '\n' ' '; echo
echo "== SPDX identifiers declared in VTK v9.7.2 ThirdParty/*/CMakeLists.txt"
for t in cgns diy2 doubleconversion eigen exodusII expat exprtk fast_float fides fmt freetype gl2ps glad h5hut hdf5 ioss jpeg jsoncpp kissfft libharu libproj libxml2 loguru lz4 lzma metaio netcdf nlohmannjson ogg pegtl png pugixml scn sqlite theora tiff token utf8 verdict viskores vpic x11 xdmf2 zlib; do
  spdx=$(curl -sS -f "https://raw.githubusercontent.com/Kitware/VTK/v9.7.2/ThirdParty/$t/CMakeLists.txt" 2>/dev/null \
    | tr '\n' ' ' | tr -s ' ' | grep -o -E 'SPDX_LICENSE_IDENTIFIER "[^"]*"' | head -1 | cut -d'"' -f2)
  echo "$t: ${spdx:-(no SPDX line found)}"
done
