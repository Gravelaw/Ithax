import csv
import sys
from collections import defaultdict

s = defaultdict(float)
n = defaultdict(int)
with open(sys.argv[1]) as f:
    for r in csv.DictReader(f):
        k = (r["workingday"], int(r["hr"]))
        s[k] += int(r["cnt"])
        n[k] += 1
for wd in ("1", "0"):
    print("workingday=" + wd, " ".join(f"{h}:{s[(wd, h)] / n[(wd, h)]:.0f}" for h in range(24)))
    print(
        "  hours counted",
        sum(n[(wd, h)] for h in range(24)),
        "daily mean",
        round(sum(s[(wd, h)] / n[(wd, h)] for h in range(24)), 1),
    )
