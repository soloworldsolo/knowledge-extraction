"""Export aggregate breakdowns; never process source/occurrence files."""
import csv,json,sys
from pathlib import Path

FIELDS=["model","arm","bucket","truth","predicted","correct","precision","recall","f1","reachable_truth",
        "literal_truth","literal_predicted","literal_correct","literal_precision","literal_recall","literal_f1",
        "positive_opportunity_misses","reversal","classification_mismatch","known_negative","contradictory","unsupported_owner",
        "amount_or_date_mismatch","unmatched","wrong_or_unannotated_roles"]
w=csv.DictWriter(sys.stdout,fieldnames=FIELDS,lineterminator="\n")
w.writeheader()
for path in sys.argv[1:]:
    result=json.loads(Path(path).read_text())
    for arm,rows in result["metrics"].items():
        for group,v in sorted(rows.items()):
            t,p,c=(v.get(x,0) for x in ("literal_truth","literal_predicted","literal_correct"))
            v.update(literal_precision=c/p if p else None,literal_recall=c/t if t else None,literal_f1=2*c/(p+t) if p+t else None,
                     positive_opportunity_misses=v.get("truth",0)-v.get("correct",0))
            w.writerow(dict(model=Path(path).stem,arm=arm,bucket=group)|{k:x for k,x in v.items() if k in FIELDS})
