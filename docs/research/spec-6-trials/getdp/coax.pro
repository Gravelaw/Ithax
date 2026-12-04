// Spec 6 annex G trial: coaxial line, 2D cross-section. Region numbers from coax.msh,
// written by trial_coax.py with Gmsh: 10 inner conductor (disc r < a), 11 gap (a < r < b),
// 1 circle r = a, 2 circle r = b. a, b, I, V are given on the command line (-setnumber).
Group {
  Core = Region[10]; Gap = Region[11]; RIn = Region[1]; ROut = Region[2];
  ElecDom = Region[{Gap}]; MagDom = Region[{Core, Gap}];
}
Function {
  eps0 = 8.8541878128e-12; mu0 = 4e-7*Pi;
  epsilon[] = eps0; nu[] = 1/mu0;
  // current density from the meshed area of the core, so the total current is I exactly
  js[Core] = Vector[0, 0, I/SurfaceArea[]{10}];
}
Constraint {
  { Name Voltage; Case { { Region RIn; Value V; } { Region ROut; Value 0; } } }
  { Name FluxWall; Case { { Region ROut; Value 0; } } }
}
Jacobian { { Name J; Case { { Region All; Jacobian Vol; } } } }
Integration { { Name G; Case { { Type Gauss; Case {
  { GeoElement Triangle; NumberOfPoints 6; } { GeoElement Line; NumberOfPoints 4; } } } } } }
FunctionSpace {
  { Name Hgrad; Type Form0;
    BasisFunction { { Name sn; NameOfCoef vn; Function BF_Node; Support ElecDom; Entity NodesOf[All]; } }
    Constraint { { NameOfCoef vn; EntityType NodesOf; NameOfConstraint Voltage; } } }
  { Name Hcurl_a; Type Form1P;
    BasisFunction { { Name se; NameOfCoef ae; Function BF_PerpendicularEdge; Support MagDom; Entity NodesOf[All]; } }
    Constraint { { NameOfCoef ae; EntityType NodesOf; NameOfConstraint FluxWall; } } }
}
Formulation {
  { Name Electrostatics; Type FemEquation;
    Quantity { { Name v; Type Local; NameOfSpace Hgrad; } }
    Equation { Galerkin { [ epsilon[] * Dof{d v}, {d v} ]; In ElecDom; Jacobian J; Integration G; } } }
  { Name Magnetostatics; Type FemEquation;
    Quantity { { Name a; Type Local; NameOfSpace Hcurl_a; } }
    Equation {
      Galerkin { [ nu[] * Dof{d a}, {d a} ]; In MagDom; Jacobian J; Integration G; }
      Galerkin { [ -js[], {a} ]; In Core; Jacobian J; Integration G; } } }
}
Resolution {
  { Name Elec; System { { Name S; NameOfFormulation Electrostatics; } }
    Operation { Generate[S]; Solve[S]; SaveSolution[S]; PostOperation[EnergyE]; } }
  { Name Mag; System { { Name S; NameOfFormulation Magnetostatics; } }
    Operation { Generate[S]; Solve[S]; SaveSolution[S]; PostOperation[EnergyM]; } }
}
PostProcessing {
  { Name Elec; NameOfFormulation Electrostatics;
    Quantity { { Name We; Value { Integral { [ 0.5 * epsilon[] * SquNorm[{d v}] ]; In ElecDom; Jacobian J; Integration G; } } } } }
  { Name Mag; NameOfFormulation Magnetostatics;
    Quantity { { Name Wm; Value { Integral { [ 0.5 * nu[] * SquNorm[{d a}] ]; In MagDom; Jacobian J; Integration G; } } } } }
}
PostOperation {
  { Name EnergyE; NameOfPostProcessing Elec; Operation { Print[ We[ElecDom], OnGlobal, Format Table, File "We.txt" ]; } }
  { Name EnergyM; NameOfPostProcessing Mag; Operation { Print[ Wm[MagDom], OnGlobal, Format Table, File "Wm.txt" ]; } }
}
