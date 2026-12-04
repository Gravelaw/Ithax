"""Kratos MeshingApplication trial: remesh with Mmg and carry fields across.

A unit square is meshed with 3-node updated-Lagrangian triangles
(J2 plasticity law). Two fields are set before the remesh:

* a nodal field TEMPERATURE = 1 + 2x + 3y;
* an integration-point field ACCUMULATED_PLASTIC_STRAIN = 0.5 + x + 2y,
  evaluated at each integration point, stored in the constitutive law.

MmgProcess2D then remeshes to a uniform target size different from the
original, and Kratos interpolates the nodal field (shape functions of the old
mesh) and the internal variable (InternalVariablesInterpolationProcess, run
once with CPT, closest point transfer, and once with LST, least-square
transfer). Known answer: both fields are linear, so a transfer that is exact
for linear fields reproduces them to round-off at the new nodes and new
integration points. The script only sets up the model, calls Kratos, and
compares with the closed-form fields.

Install and run (Python 3.13, Linux x86-64; wheels from PyPI):

    python3.13 -m venv venv
    venv/bin/pip install KratosMultiphysics==10.4.4 \
        KratosStructuralMechanicsApplication==10.4.4 \
        KratosMeshingApplication==10.4.4 KratosConstitutiveLawsApplication==10.4.4
    venv/bin/python -I trial_remesh_transfer.py > output.txt
"""

import KratosMultiphysics as KM
import KratosMultiphysics.ConstitutiveLawsApplication
import KratosMultiphysics.MeshingApplication as MA
import KratosMultiphysics.StructuralMechanicsApplication

N = 10  # cells per side of the original mesh
H_NEW = 0.037  # target size of the new mesh (original 0.1)


def nodal_exact(x, y):
    return 1.0 + 2.0 * x + 3.0 * y


def gp_exact(x, y):
    return 0.5 + x + 2.0 * y


def build(model, name):
    mp = model.CreateModelPart(name, 2)
    mp.ProcessInfo[KM.DOMAIN_SIZE] = 2
    mp.ProcessInfo[KM.STEP] = 1
    mp.ProcessInfo[KM.NL_ITERATION_NUMBER] = 1
    mp.AddNodalSolutionStepVariable(KM.DISPLACEMENT)
    mp.AddNodalSolutionStepVariable(KM.TEMPERATURE)
    prop = mp.CreateNewProperties(1)
    law = KM.KratosGlobals.GetConstitutiveLaw("SmallStrainJ2PlasticityPlaneStrain2DLaw").Clone()
    prop.SetValue(KM.CONSTITUTIVE_LAW, law)
    prop.SetValue(KM.YOUNG_MODULUS, 210e9)
    prop.SetValue(KM.POISSON_RATIO, 0.3)
    prop.SetValue(KM.DENSITY, 7850.0)
    nid = 0
    for j in range(N + 1):
        for i in range(N + 1):
            nid += 1
            mp.CreateNewNode(nid, i / N, j / N, 0.0)
    eid = 0
    for j in range(N):
        for i in range(N):
            a = j * (N + 1) + i + 1
            b, c, d = a + 1, a + N + 2, a + N + 1
            for tri in ((a, b, c), (a, c, d)):
                eid += 1
                mp.CreateNewElement("UpdatedLagrangianElement2D3N", eid, list(tri), prop)
    skin = mp.CreateSubModelPart("Skin")
    skin.AddNodes([n.Id for n in mp.Nodes if n.X in (0.0, 1.0) or n.Y in (0.0, 1.0)])
    for node in mp.Nodes:
        node.SetSolutionStepValue(KM.TEMPERATURE, nodal_exact(node.X, node.Y))
        node.SetValue(MA.METRIC_TENSOR_2D, [1.0 / H_NEW**2, 1.0 / H_NEW**2, 0.0])
    KM.VariableUtils().AddDof(KM.DISPLACEMENT_X, mp)
    KM.VariableUtils().AddDof(KM.DISPLACEMENT_Y, mp)
    for elem in mp.Elements:
        elem.Initialize(mp.ProcessInfo)
    set_gp(mp)
    return mp


def gp_coords(elem):
    geom = elem.GetGeometry()
    return [
        (
            sum(n * node.X for n, node in zip(row, geom, strict=False)),
            sum(n * node.Y for n, node in zip(row, geom, strict=False)),
        )
        for row in shape_rows(elem)
    ]


def shape_rows(elem):
    m = elem.GetGeometry().ShapeFunctionsValues()
    return [[m[g, k] for k in range(m.Size2())] for g in range(m.Size1())]


def set_gp(mp):
    var = KM.KratosGlobals.GetVariable("ACCUMULATED_PLASTIC_STRAIN")
    for elem in mp.Elements:
        vals = [gp_exact(x, y) for x, y in gp_coords(elem)]
        elem.SetValuesOnIntegrationPoints(var, vals, mp.ProcessInfo)


def check(mp, label):
    var = KM.KratosGlobals.GetVariable("ACCUMULATED_PLASTIC_STRAIN")
    nerr = max(
        abs(n.GetSolutionStepValue(KM.TEMPERATURE) - nodal_exact(n.X, n.Y)) for n in mp.Nodes
    )
    errs = []
    inner = []
    for elem in mp.Elements:
        got = elem.CalculateOnIntegrationPoints(var, mp.ProcessInfo)
        for v, (x, y) in zip(got, gp_coords(elem), strict=False):
            errs.append(abs(v - gp_exact(x, y)))
            if min(x, y, 1 - x, 1 - y) > 0.2:
                inner.append(errs[-1])
    print(
        f"{label}: {mp.NumberOfNodes()} nodes, {mp.NumberOfElements()} elements, {len(errs)} integration points; "
        f"max |TEMPERATURE - exact| = {nerr:.3e}; ACCUMULATED_PLASTIC_STRAIN |error| max {max(errs):.3e}, "
        f"mean {sum(errs) / len(errs):.3e}, max more than 0.2 from the edges {max(inner):.3e}"
    )


def main():
    print("Kratos", KM.KratosGlobals.Kernel.Version())
    for kind in ("CPT", "LST"):
        model = KM.Model()
        mp = build(model, "Main")
        check(mp, f"{kind} before remesh")
        params = KM.Parameters(f"""{{
            "framework": "Lagrangian",
            "interpolate_nodal_values": true,
            "internal_variables_parameters": {{
                "interpolation_type": "{kind}",
                "internal_variable_interpolation_list": ["ACCUMULATED_PLASTIC_STRAIN"]
            }},
            "echo_level": 0
        }}""")
        KM.FindNodalHNonHistoricalProcess(mp).Execute()  # LST needs the nodal size
        MA.MmgProcess2D(mp, params).Execute()
        check(mp, f"{kind} after remesh ")


if __name__ == "__main__":
    main()
