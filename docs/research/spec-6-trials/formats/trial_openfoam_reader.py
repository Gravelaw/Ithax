"""Spec 6 trial: read OpenFOAM results into VTK without OpenFOAM installed.

OpenFOAM is not installed in this container (the annex B trial ran it elsewhere), so this
writes by hand the smallest OpenFOAM case that holds results: two hexahedral cells side by
side, patches "inlet", "outlet" and "walls", and fields U and p in time folder 0. It then
reads the case with VTK's vtkOpenFOAMReader through pyvista.OpenFOAMReader and checks the
cell count, the patch names (OpenFOAM's named regions) and the field values. foamToVTK, the
converter that ships with OpenFOAM (GPL-3.0), is the other route and was not run.

Install (scratch venv, outside the repository):
    uv venv -p 3.12 gm && VIRTUAL_ENV=$PWD/gm uv pip install pyvista==0.49.3   # vtk 9.7.2
Run (from this folder):
    <venv>/bin/python trial_openfoam_reader.py > output_openfoam_reader.txt
"""

import tempfile
from pathlib import Path

import numpy as np
import pyvista as pv

HEADER = """FoamFile
{{
    format      ascii;
    class       {cls};
    location    "{loc}";
    object      {obj};
}}
"""


def p(i: int, j: int, k: int) -> int:
    return i + 3 * j + 6 * k


def write(path: Path, cls: str, obj: str, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEADER.format(cls=cls, loc=path.parent.name, obj=obj) + body)


def case(root: Path) -> None:
    pts = [(i, j, k) for k in (0, 1) for j in (0, 1) for i in (0, 1, 2)]
    faces = [[1, 4, 10, 7]]  # internal face x=1, normal +x from cell 0 to cell 1
    owner = [0]
    faces += [[0, 6, 9, 3]]  # inlet, x=0
    owner += [0]
    faces += [[2, 5, 11, 8]]  # outlet, x=2
    owner += [1]
    for c in (0, 1):  # walls: y=0, y=1, z=0, z=1 of each cell, outward normals
        faces += [
            [c, c + 1, c + 7, c + 6],
            [c + 3, c + 9, c + 10, c + 4],
            [c, c + 3, c + 4, c + 1],
            [c + 6, c + 7, c + 10, c + 9],
        ]
        owner += [c] * 4
    mesh = root / "constant" / "polyMesh"
    write(
        mesh / "points",
        "vectorField",
        "points",
        f"{len(pts)}\n(\n" + "".join(f"({x} {y} {z})\n" for x, y, z in pts) + ")\n",
    )
    write(
        mesh / "faces",
        "faceList",
        "faces",
        f"{len(faces)}\n(\n" + "".join(f"4({' '.join(map(str, f))})\n" for f in faces) + ")\n",
    )
    write(
        mesh / "owner",
        "labelList",
        "owner",
        f"{len(owner)}\n(\n" + "\n".join(map(str, owner)) + "\n)\n",
    )
    write(mesh / "neighbour", "labelList", "neighbour", "1\n(\n1\n)\n")
    write(
        mesh / "boundary",
        "polyBoundaryMesh",
        "boundary",
        """3
(
    inlet  { type patch; nFaces 1; startFace 1; }
    outlet { type patch; nFaces 1; startFace 2; }
    walls  { type wall;  nFaces 8; startFace 3; }
)
""",
    )
    write(
        root / "system" / "controlDict",
        "dictionary",
        "controlDict",
        "application foamRun;\nstartTime 0;\nendTime 1;\ndeltaT 1;\nwriteFormat ascii;\n",
    )
    write(
        root / "0" / "U",
        "volVectorField",
        "U",
        """dimensions [0 1 -1 0 0 0 0];
internalField nonuniform List<vector> 2((1 0 0) (2 0 0));
boundaryField
{
    inlet  { type fixedValue; value uniform (1 0 0); }
    outlet { type zeroGradient; }
    walls  { type noSlip; }
}
""",
    )
    write(
        root / "0" / "p",
        "volScalarField",
        "p",
        """dimensions [0 2 -2 0 0 0 0];
internalField nonuniform List<scalar> 2(0.5 0.25);
boundaryField
{
    inlet  { type zeroGradient; }
    outlet { type fixedValue; value uniform 0; }
    walls  { type zeroGradient; }
}
""",
    )
    (root / "case.foam").write_text("")


def main() -> None:
    print(f"pyvista {pv.__version__}, vtk {pv.vtk_version_info}")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        case(root)
        reader = pv.OpenFOAMReader(str(root / "case.foam"))
        print(
            f"time values {reader.time_values}; patch arrays {reader.patch_array_names}; "
            f"cell arrays {reader.cell_array_names}"
        )
        reader.enable_all_patch_arrays()
        data = reader.read()
        internal = data["internalMesh"]
        print(
            f"blocks {data.keys()}; internalMesh {internal.n_cells} cells, "
            f"{internal.n_points} points, cell types {sorted(set(internal.celltypes))}"
        )
        print(
            f"  cell U {internal.cell_data['U'].tolist()}; cell p {internal.cell_data['p'].tolist()}"
        )
        print(
            f"  expected U [[1, 0, 0], [2, 0, 0]], p [0.5, 0.25]: "
            f"{np.allclose(internal.cell_data['U'], [[1, 0, 0], [2, 0, 0]]) and np.allclose(internal.cell_data['p'], [0.5, 0.25])}"
        )
        patches = data["boundary"]
        for name in patches.keys():
            blk = patches[name]
            print(f"  patch {name}: {blk.n_cells} faces, arrays {list(blk.cell_data)}")


if __name__ == "__main__":
    main()
