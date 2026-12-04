"""Run trial_taylor.py with a starter built from source against the open reader
(OpenCourant's reader/ tree) instead of Siemens's proprietary libhm_reader.

Build (Ubuntu 24.04: gfortran, g++, cmake; about 8 min for the reader on 4 cores,
longer for the starter):
  git clone --depth 1 https://github.com/OpenCourant/opencourant oc
  cd oc/starter && ./build_script.sh -arch=linux64_gf -release -open_reader -nt=4
  # The link fails with four undefined cpp_* reader functions unless the
  # compatibility options documented in starter/CMakeLists.txt are on:
  cd cbuild_starter_linux64_gf && cmake -DHM_READER_LEGACY_INCLUDE_API=ON \
      -DHM_READER_LEGACY_PART_API=ON -DHM_READER_NO_RBODIES_FROM_RIGID_PARTS=ON . && make -j4
  cp starter_linux64_gf ../../exec/
  # gives oc/exec/starter_linux64_gf and oc/exec/libopen_reader_linux64.so

Usage:
  python3 run_open_reader.py <release tree OpenCourant/> <source clone oc/> <empty workdir> > output_open_reader.txt

The script copies the release tree, replaces the starter, removes the proprietary reader
library, puts the open reader in its place on LD_LIBRARY_PATH, prints the starter's dynamic
dependencies, then runs the same four cases as trial_taylor.py. Every process runs under
docs/research/trial_children.py (review of #303).
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import path_arg, run_supervised

HERE = Path(__file__).resolve().parent
READER = Path("extlib/hm_reader/linux64")


def prepare(release: Path, src: Path, work: Path) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    tree = work / "OpenCourant-open-reader"
    shutil.copytree(release, tree, symlinks=True)
    shutil.copy2(src / "exec" / "starter_linux64_gf", tree / "exec" / "starter_linux64_gf")
    (tree / READER / "libhm_reader_linux64.so").unlink(missing_ok=True)
    shutil.copy2(src / "exec" / "libopen_reader_linux64.so", tree / READER)
    return tree


def backtrace(tree: Path, first: Path) -> None:
    print("\nstarter listing, error lines:")
    listing = (first / "ELASTIC_0000.out").read_text(errors="replace").splitlines()
    hits = [i for i, line in enumerate(listing) if "ERROR ID" in line]
    print("\n".join([line for i in hits for line in listing[i : i + 2]][:4]))
    print("gdb backtrace of the starter on the elastic deck:")
    env = dict(
        os.environ,
        RAD_CFG_PATH=str(tree / "hm_cfg_files"),
        LD_LIBRARY_PATH=str(tree / READER),
        OMP_STACKSIZE="400m",
    )
    cmd = [
        "gdb",
        "-q",
        "-batch",
        "-ex",
        "run",
        "-ex",
        "bt",
        "--args",
        str(tree / "exec" / "starter_linux64_gf"),
        "-i",
        "ELASTIC_0000.rad",
        "-np",
        "1",
    ]
    done = run_supervised(
        cmd, 600.0, cwd=first, env=env, check=False
    )  # exit: gdb runs a crashing starter
    lines = [
        line for line in (done.stdout + done.stderr).splitlines() if re.search(r"signal|^#", line)
    ]
    for line in lines[:8]:
        line = re.sub(r" \(\) from .*", "", line)
        print(re.sub(r"std::__cxx11::basic_string<[^)]*>", "std::string", line))


def main() -> None:
    release, src, work = path_arg(1), path_arg(2), path_arg(3)
    tree = prepare(release, src, work)
    commit = run_supervised(["git", "-C", str(src), "rev-parse", "HEAD"], 60.0, check=True)
    print(f"starter commit: {commit.stdout.strip()}")
    print("starter NEEDED:")
    elf = run_supervised(
        ["readelf", "-d", str(tree / "exec" / "starter_linux64_gf")], 60.0, check=True
    )
    print(
        "\n".join(f"  {line.split()[-1]}" for line in elf.stdout.splitlines() if "NEEDED" in line)
    )
    print(f"proprietary reader present: {len(list((tree / READER).glob('libhm_reader*')))} file(s)")
    env = dict(os.environ, OPENCOURANT_PATH=str(tree))
    taylor = run_supervised(
        [sys.executable, "-I", str(HERE / "trial_taylor.py"), str(work / "runs")],
        7200.0,
        env=env,
        check=True,
    )
    print(taylor.stdout, end="")
    first = work / "runs" / "elastic"
    out = first / "ELASTIC_0000.out"
    if not (out.exists() and "NORMAL TERMINATION" in out.read_text(errors="replace")):
        backtrace(tree, first)


if __name__ == "__main__":
    main()
