"""Spec 6 trial: can face names be carried inside a STEP file with plain OCP (XCAF)?

build123d's export_step writes only the top label (see output_build123d.txt). This writes a
plate with a hole through OCCT's XCAF document, giving three faces names as sub-shape labels,
and checks whether the names reach the STEP text and come back on re-import. The file it
writes, plate_named.step, is read again by trial_gmsh_occ.py with Gmsh's
Geometry.OCCImportLabels option.

Install (scratch venv, outside the repository):
    uv venv -p 3.12 b123 && VIRTUAL_ENV=$PWD/b123 uv pip install build123d==0.13.0
    (brings cadquery-ocp-novtk 8.0.1.1.0, i.e. OCP over OCCT 8.0.1)
Run (from this folder):
    <venv>/bin/python trial_ocp_xcaf_names.py > output_ocp_xcaf_names.txt
    <venv>/bin/python trial_ocp_xcaf_names.py --subshape-names >> output_ocp_xcaf_names.txt
    and the same two runs with the cadquery venv (cadquery==2.8.0, OCP 7.9.3), whose
    Interface_Static still knows the write.stepcaf.subshapes.name switch.
    The OCCT transfer banners (lines of asterisks) are filtered out of output_*.txt.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Controller
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label
from trial_children import has_flag

try:  # OCP 8 (cadquery-ocp-novtk 8.0.1)
    from OCP.collections import Sequence_TDF_Label
except ImportError:  # OCP 7.9 (cadquery-ocp 7.9.3)
    from OCP.TDF import TDF_LabelSequence as Sequence_TDF_Label
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.XCAFDoc import XCAFDoc_DocumentTool

HERE = Path(__file__).parent
FACE = getattr(TopoDS, "Face_s", None) or TopoDS.Face  # OCP 8 dropped the _s suffix
OUT = HERE / "plate_named.step"


def build() -> object:
    box = BRepPrimAPI_MakeBox(100.0, 40.0, 5.0).Shape()  # [0,100]x[0,40]x[0,5]
    cyl = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(50, 20, -5), gp_Dir(0, 0, 1)), 5.0, 15.0)
    return BRepAlgoAPI_Cut(box, cyl.Shape()).Shape()


def centre(face: object) -> tuple[float, float, float]:
    props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face, props)
    c = props.CentreOfMass()
    return (round(c.X(), 3), round(c.Y(), 3), round(c.Z(), 3))


def name_for(c: tuple[float, float, float]) -> str | None:
    if c[0] == 0.0:
        return "clamped_end"
    if c[0] == 100.0:
        return "loaded_end"
    if c == (50.0, 20.0, 2.5):  # centroid of the full cylindrical hole face
        return "hole"
    return None


def write(shape: object) -> None:
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    root = tool.AddShape(shape, False)
    TDataStd_Name.Set_s(root, TCollection_ExtendedString("plate"))
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = FACE(exp.Current())
        name = name_for(centre(face))
        if name:
            sub = tool.AddSubShape(root, face)
            TDataStd_Name.Set_s(sub, TCollection_ExtendedString(name))
            print(f"named face at {centre(face)} -> {name}")
        exp.Next()
    writer = STEPCAFControl_Writer()
    writer.SetNameMode(True)
    writer.Transfer(doc, STEPControl_AsIs)
    assert writer.Write(str(OUT)) == IFSelect_RetDone
    text = OUT.read_text()
    for n in ("plate", "clamped_end", "loaded_end", "hole"):
        print(f"  {n!r} in STEP text: {n in text}")


def read_back() -> None:
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    assert reader.ReadFile(str(OUT)) == IFSelect_RetDone
    reader.Transfer(doc)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    labels = Sequence_TDF_Label()
    tool.GetFreeShapes(labels)
    for i in range(1, labels.Length() + 1):
        lab = labels.Value(i)
        subs = Sequence_TDF_Label()
        tool.GetSubShapes_s(lab, subs)
        print(f"  free shape {i}: {label_name(lab)!r}, {subs.Length()} named sub-shapes")
        for j in range(1, subs.Length() + 1):
            s = subs.Value(j)
            print(f"    {label_name(s)!r} at {centre(tool.GetShape_s(s))}")


def label_name(lab: TDF_Label) -> str:
    attr = TDataStd_Name()
    if lab.FindAttribute(TDataStd_Name.GetID_s(), attr):
        return TCollection_AsciiString(attr.Get()).ToCString()
    return ""


if __name__ == "__main__":
    import OCP

    print(
        "OCP",
        getattr(OCP, "__version__", "?"),
        "argv",
        ["--subshape-names"] if has_flag("--subshape-names") else [],
    )
    if has_flag("--subshape-names"):
        # OCCT switches, off by default: write and read names of sub-shapes (faces)
        STEPControl_Controller.Init_s()
        print(
            "write.stepcaf.subshapes.name =",
            Interface_Static.SetIVal_s("write.stepcaf.subshapes.name", 1),
        )
        print(
            "read.stepcaf.subshapes.name =",
            Interface_Static.SetIVal_s("read.stepcaf.subshapes.name", 1),
        )
    write(build())
    print("read back with STEPCAFControl_Reader")
    read_back()
