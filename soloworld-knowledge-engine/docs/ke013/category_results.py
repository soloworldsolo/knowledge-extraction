"""CSV generation from redacted aggregate results."""
import csv
import json
from pathlib import Path
import sys

d=Path(sys.argv[1])
panels=[("narrative",json.loads((d/"results.json").read_text())["heldout"])]
if (d/"structured-diagnostic.json").exists():
    panels.append(("structured_diagnostic",json.loads((d/"structured-diagnostic.json").read_text())["heldout"]))
with (d/"category-results.csv").open("w",newline="") as f:
    w=csv.writer(f,lineterminator="\n")
    w.writerow(("panel","arm","slice_type","slice","references","predicted","matched","precision","recall","f1","unmatched","missed"))
    for panel,arms in panels:
        for arm,r in sorted(arms.items()):
            for t in ("literal_by_category","literal_by_language","literal_by_domain","by_predicate","by_role"):
                for k,m in sorted(r[t].items()):
                    w.writerow((panel,arm,t,k,*(m[a] for a in ("truth","predicted","matched","precision","recall","f1","unmatched_predictions","missed"))))
