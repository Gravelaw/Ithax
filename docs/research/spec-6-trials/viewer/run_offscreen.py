"""Spec 6 trial: which VTK render window works headless in the research container.

Runs trial_offscreen.py under each back end in turn (no display, Xvfb, EGL, OSMesa), then
the payload step, each under docs/research/trial_children.py (review of #303).
System packages present (Ubuntu 24.04): libegl-mesa0, libgl1-mesa-dri, libglx-mesa0, xvfb;
no libOSMesa. Images go to a temporary folder; nothing is written into the repository.

Usage: python3 run_offscreen.py <venv python> > output_offscreen.txt
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import command_arg, env_text, exit_status, run_supervised

HERE = Path(__file__).resolve().parent
XVFB = ["xvfb-run", "-a", "-s", "-screen 0 1024x768x24"]
WINDOW = "VTK_DEFAULT_OPENGL_WINDOW"


def render(
    py: str, out: str, label: str, window: str | None = None, prefix: tuple[str, ...] = ()
) -> list[str]:
    env = {k: v for k, v in os.environ.items() if k != "DISPLAY"}
    if window:
        env[WINDOW] = window
    cmd = [*prefix, py, str(HERE / "trial_offscreen.py"), out, label]
    done = run_supervised(
        cmd, 900.0, env=env, merge_stderr=True, check=False
    )  # exit: recorded per back end; OSMesa crashes
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    return [*lines, f"  exit status {exit_status(done)}"]


def main() -> None:
    py = command_arg(1)
    version = run_supervised([py, "-c", "import vtk; print(vtk.__version__)"], 120.0, check=True)
    print(f"vtk: {version.stdout.strip()}; DISPLAY='{env_text('DISPLAY')}'")
    with tempfile.TemporaryDirectory() as out:
        for label, window, prefix in (
            ("default-no-display", None, ()),
            ("xvfb", None, tuple(XVFB)),
            ("egl", "vtkEGLRenderWindow", ()),
            ("osmesa", "vtkOSOpenGLRenderWindow", ()),
        ):
            *lines, status = render(py, out, label, window, prefix)
            print((lines[-1] if lines else "")[:400])
            print(status)
        print("\n".join(render(py, out, "payload", "vtkEGLRenderWindow")[-6:-1]))
        for path in sorted(Path(out).iterdir()):
            print(f"  {path.stat().st_size} {path.name}")


if __name__ == "__main__":
    main()
