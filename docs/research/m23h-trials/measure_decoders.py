"""Measure decoders for the decode-worker note (#560): wall time, peak RSS, exit, in a child.

Run in WSL from the Ithax venv: python docs/research/m23h-trials/measure_decoders.py <out.json> [case ...]
(docs/research/m23h-decode-worker.md). A case filter reruns only the cases whose name holds it.
Each case runs `python -I -c <decode>` as a child with the file on stdin and no limits, so the
numbers show what a decode costs unbounded (then a second pass under a 2 GiB RLIMIT_DATA, 60 s).
"""

import io
import json
import os
import resource
import subprocess
import sys
import time

import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq

CASES = {}


def case(name):
    def wrap(f):
        CASES[name] = f
        return f

    return wrap


def parquet(table, **o):
    b = io.BytesIO()
    pq.write_table(table, b, **o)
    return b.getvalue()


XLSX = "import io,sys,openpyxl\nwb=openpyxl.load_workbook(io.BytesIO(sys.stdin.buffer.read()),read_only=True,data_only=True)\nn=0\nfor r in wb.active.iter_rows(values_only=True):\n    n+=sum(1 for c in r)\nprint(n)"
PQ = "import io,sys,pyarrow.parquet as pq\nt=pq.read_table(io.BytesIO(sys.stdin.buffer.read()))\nrows=t.to_pylist()\nprint(len(rows))"
PQ_FOOTER = "import io,sys,pyarrow.parquet as pq\nm=pq.ParquetFile(io.BytesIO(sys.stdin.buffer.read())).metadata\nprint(m.num_rows, sum(m.row_group(g).total_byte_size for g in range(m.num_row_groups)))"
SD = "import sys,tempfile,os,pysd\nd=tempfile.mkdtemp()\np=os.path.join(d,'m.xmile')\nopen(p,'wb').write(sys.stdin.buffer.read())\npysd.read_xmile(p,initialize=False)\nprint('ok')"
NOOP = "import sys\nsys.stdin.buffer.read()\nprint('ok')"
NOOP_PQ = "import sys,pyarrow.parquet\nsys.stdin.buffer.read()\nprint('ok')"
NOOP_XL = "import sys,openpyxl\nsys.stdin.buffer.read()\nprint('ok')"
NOOP_SD = "import sys,pysd\nsys.stdin.buffer.read()\nprint('ok')"


def xlsx_far(row):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "a"
    ws["B1"] = "b"
    ws.cell(row=row, column=16384, value="x")
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def xlsx_honest():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["t", "v"])
    for i in range(1000):
        ws.append([i, i * 0.5])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def aborting():
    raw = bytearray(
        parquet(
            pa.table({"s": ["a", "bb", "a", None, "ccc"] * 3, "n": [1.5, 2, 3, None, 4] * 3}),
            compression="none",
            data_page_version="1.0",
        )
    )
    raw[220] = 0
    return bytes(raw)


def repeated(rows):
    # built in a child, so this process stays small: a forked child's ru_maxrss starts at its parent's RSS
    code = f"import io,sys,pyarrow as pa,pyarrow.parquet as pq\nb=io.BytesIO()\npq.write_table(pa.table({{'name':['the same text value']*{rows},'t':[1.0]*{rows}}}),b,compression='zstd')\nsys.stdout.buffer.write(b.getvalue())"
    return subprocess.run([sys.executable, "-c", code], capture_output=True, check=True).stdout


XMILE_HEAD = '<?xml version="1.0" encoding="utf-8"?><xmile version="1.0" xmlns="http://docs.oasis-open.org/xmile/ns/XMILE/v1.0"><header><vendor>x</vendor><product version="1">x</product></header><sim_specs><start>0</start><stop>1</stop><dt>1</dt></sim_specs><model><variables>'


def xmile(eq):
    return (
        XMILE_HEAD
        + f'<aux name="a"><eqn>{eq}</eqn></aux><aux name="b"><eqn>1</eqn></aux></variables></model></xmile>'
    ).encode()


FILES = {
    "noop python": (NOOP, b"x"),
    "import pyarrow only": (NOOP_PQ, b"x"),
    "import openpyxl only": (NOOP_XL, b"x"),
    "import pysd only": (NOOP_SD, b"x"),
    "xlsx honest 1000x2": (XLSX, None),
    "xlsx far cell row 20000": (XLSX, None),
    "xlsx far cell row 100000": (XLSX, None),
    "parquet honest 1000x2": (PQ, None),
    "parquet aborting footer": (PQ, None),
    "parquet 8M repeated rows (zstd) read": (PQ, None),
    "parquet 8M repeated rows footer only": (PQ_FOOTER, None),
    "xmile honest": (SD, None),
    "xmile nested parens 5000": (SD, None),
    "xmile long sum 200000 terms": (SD, None),
}


def data(name):
    return {
        "xlsx honest 1000x2": xlsx_honest,
        "xlsx far cell row 20000": lambda: xlsx_far(20000),
        "xlsx far cell row 100000": lambda: xlsx_far(100000),
        "parquet honest 1000x2": lambda: parquet(
            pa.table({"t": list(range(1000)), "v": [i * 0.5 for i in range(1000)]})
        ),
        "parquet aborting footer": aborting,
        "parquet 8M repeated rows (zstd) read": lambda: repeated(8_000_000),
        "parquet 8M repeated rows footer only": lambda: repeated(8_000_000),
        "xmile honest": lambda: xmile("b*2"),
        "xmile nested parens 5000": lambda: xmile("(" * 5000 + "b" + ")" * 5000),
        "xmile long sum 200000 terms": lambda: xmile("+".join(["b"] * 200000)),
    }[name]()


def run(code, raw, limit, wall):
    import threading

    def pre():
        if limit:
            resource.setrlimit(resource.RLIMIT_DATA, (limit, limit))

    env = {
        **os.environ,
        "ARROW_DEFAULT_MEMORY_POOL": "system",
        "OMP_NUM_THREADS": "2",
        "ARROW_IO_THREADS": "2",
    }
    t = time.monotonic()
    p = subprocess.Popen(
        [sys.executable, "-I", "-c", code],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        preexec_fn=pre,
        env=env,
    )
    err = bytearray()

    def feed():
        try:
            p.stdin.write(raw)
            p.stdin.close()
        except OSError:
            pass

    def drain():
        err.extend(p.stderr.read()[-4000:])

    timed = [False]

    def kill():
        timed[0] = True
        try:
            p.kill()
        except OSError:
            pass

    th = [threading.Thread(target=feed, daemon=True), threading.Thread(target=drain, daemon=True)]
    for x in th:
        x.start()
    timer = threading.Timer(wall, kill)
    timer.start()
    _, status, ru = os.wait4(p.pid, 0)
    timer.cancel()
    el = time.monotonic() - t
    for x in th:
        x.join(5)
    p.returncode = os.waitstatus_to_exitcode(status)
    return el, p.returncode, timed[0], ru.ru_maxrss / 1024, bytes(err).decode(errors="replace")


results = []
only = sys.argv[2:]
for name, (code, raw) in FILES.items():
    if only and not any(o in name for o in only):
        continue
    raw = raw if raw is not None else data(name)
    for limit, wall in ((None, 300), (2 << 30, 60)):
        el, rc, timed, rss, err = run(code, raw, limit, wall)
        r = {
            "case": name,
            "bytes": len(raw),
            "limit": "2 GiB data, 60 s" if limit else "none, 300 s",
            "wall_s": round(el, 2),
            "exit": rc,
            "timed_out": timed,
            "peak_rss_mib": round(rss, 1),
            "stderr_tail": err.strip().splitlines()[-1][:160] if err.strip() else "",
        }
        print(json.dumps(r), flush=True)
        results.append(r)
json.dump(results, open(sys.argv[1], "w"), indent=1)
