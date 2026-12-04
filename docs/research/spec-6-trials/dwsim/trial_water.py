"""Spec 6 annex H trial: DWSIM 9.0.5 driven headless on Linux from Python (pythonnet).

The script builds a flowsheet through DWSIM.Automation, asks DWSIM to solve it and reads
the results. It runs DWSIM in-process in this Python process only for the trial; the
adapter proposed in the note runs such a script as a separate worker process.

Install (outside the repository; the .deb is 221 MB and unpacks to 783 MB):
    apt-get install dotnet-runtime-8.0         # 8.0.34 on Ubuntu 24.04
    curl -L -o dwsim_9.0.5-amd64.deb \
      https://sourceforge.net/projects/dwsim/files/DWSIM/DWSIM%209.0/9.0.5/dwsim_9.0.5-amd64.deb/download
    # SHA-256 52c041b1d659ea26e22750e8b7045c7bc68d3d95f6384abe28d07d967eafa20c
    dpkg-deb -x dwsim_9.0.5-amd64.deb x        # unpacked, not installed
    uv venv -p 3.12 venv && VIRTUAL_ENV=$PWD/venv uv pip install pythonnet==3.2.1
Run (from any folder; DWSIM's folder is the argument):
    <venv>/bin/python -I trial_water.py x/usr/local/lib/dwsim > output.txt

Cases, pure water with DWSIM's Steam Tables property package (IAPWS-IF97):
  boil    a stream at 101325 Pa with vapour fraction 0 (flash spec PVF).
          Known: normal boiling point 373.124 K (IAPWS-95; IAPWS R6-95(2018)).
  heater  1 kg/s at 300 K and 101325 Pa through a Heater adding 100 kW, no pressure drop.
          Known: energy balance, h_out - h_in = Q / m = 100 kJ/kg exactly.
"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pythonnet import load
from trial_children import path_arg

ASSEMBLIES = (
    "CapeOpen",
    "DWSIM.Automation",
    "DWSIM.Interfaces",
    "DWSIM.GlobalSettings",
    "DWSIM.SharedClasses",
    "DWSIM.Thermodynamics",
    "DWSIM.UnitOperations",
)


def load_dwsim(folder: str) -> None:
    """Load DWSIM's assemblies from ``folder`` and bind the names the cases use. Done in
    main(), not at import, so importing this file runs nothing (review of #303)."""
    global Automation3, Settings, ObjectType, PropertyPackages, UnitOperations, Directory  # noqa: PLW0603
    load("coreclr")
    import clr

    for name in ASSEMBLIES:
        clr.AddReference(os.path.join(folder, name + ".dll"))
    from DWSIM.Automation import Automation3
    from DWSIM.GlobalSettings import Settings
    from DWSIM.Interfaces.Enums.GraphicObjects import ObjectType
    from DWSIM.Thermodynamics import PropertyPackages
    from DWSIM.UnitOperations import UnitOperations
    from System.IO import Directory


KNOWN_TB = 373.124


def flowsheet(automation):
    sim = automation.CreateFlowsheet()
    water = sim.AvailableCompounds["Water"]
    sim.SelectedCompounds.Add(water.Name, water)
    package = PropertyPackages.SteamTablesPropertyPackage()
    sim.AddPropertyPackage(package)
    return sim, package


def stream(sim, package, name, x):
    obj = sim.AddObject(ObjectType.MaterialStream, x, 50, name)
    material = obj.GetAsObject()
    material.PropertyPackage = package
    return obj, material


def boil(automation) -> None:
    sim, package = flowsheet(automation)
    _, feed = stream(sim, package, "feed", 50)
    feed.SetMassFlow(1.0)
    feed.SetPressure(101325.0)
    feed.SetFlashSpec("PVF")
    feed.Phases[2].Properties.molarfraction = 0.0
    errors = automation.CalculateFlowsheet2(sim)
    t = feed.GetTemperature()
    print(
        f"boil    errors {len(errors) if errors else 0}: T {t:.4f} K, IAPWS-95 {KNOWN_TB} K,"
        f" difference {t - KNOWN_TB:+.4f} K"
    )


def heater(automation) -> None:
    sim, package = flowsheet(automation)
    feed_obj, feed = stream(sim, package, "feed", 50)
    out_obj, out = stream(sim, package, "product", 250)
    duty_obj = sim.AddObject(ObjectType.EnergyStream, 150, 120, "duty")
    heat_obj = sim.AddObject(ObjectType.Heater, 150, 50, "heater")
    sim.ConnectObjects(feed_obj.GraphicObject, heat_obj.GraphicObject, -1, -1)
    sim.ConnectObjects(heat_obj.GraphicObject, out_obj.GraphicObject, -1, -1)
    sim.ConnectObjects(duty_obj.GraphicObject, heat_obj.GraphicObject, -1, -1)
    unit = heat_obj.GetAsObject()
    unit.CalcMode = UnitOperations.Heater.CalculationMode.HeatAdded
    unit.DeltaQ = 100.0  # kW
    unit.DeltaP = 0.0
    feed.SetTemperature(300.0)
    feed.SetPressure(101325.0)
    feed.SetMassFlow(1.0)
    errors = automation.CalculateFlowsheet2(sim)
    h_in = feed.Phases[0].Properties.enthalpy  # kJ/kg, overall phase
    h_out = out.Phases[0].Properties.enthalpy
    print(
        f"heater  errors {len(errors) if errors else 0}: T_out {out.GetTemperature():.4f} K,"
        f" h_in {h_in:.4f} kJ/kg, h_out {h_out:.4f} kJ/kg, h_out - h_in {h_out - h_in:.6f}"
        f" kJ/kg, known 100 kJ/kg"
    )


def main() -> None:
    folder = str(path_arg(1))
    load_dwsim(folder)
    Directory.SetCurrentDirectory(folder)
    Settings.SolverMode = 0
    began = time.perf_counter()
    automation = Automation3()
    print(
        f"DWSIM.Automation {automation.GetType().Assembly.GetName().Version},"
        f" start {time.perf_counter() - began:.1f} s"
    )
    for case in (boil, heater):
        began = time.perf_counter()
        case(automation)
        print(f"        time {time.perf_counter() - began:.2f} s")


if __name__ == "__main__":
    main()
