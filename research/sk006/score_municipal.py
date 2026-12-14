"""Sealed independent render annotation scoring; never prints amounts."""
import json,sys,hashlib,time,resource
from pathlib import Path
import fitz
from municipal_probe import candidates

def sha(b):return hashlib.sha256(b).hexdigest()
def score(pdf,gold_file):
    started=time.monotonic()
    assert sha(Path(__file__).with_name("municipal_probe.py").read_bytes())=="ee59e38152fd0c411277c2f559c52d11439f4d946d6fc0ee4db9bb7e22615e65"
    graw=Path(gold_file).read_bytes()
    assert sha(graw)=="bd748cb3cb8f903f6f003858ab7181dc3fddedfe37efca9970527f1da47caa81"
    g=json.loads(graw);raw=Path(pdf).read_bytes()
    assert sha(raw)==g["source_sha256"]
    with fitz.open(stream=raw,filetype="pdf") as doc:o,states=candidates(doc[g["page"]-1],g["source_sha256"])
    sample=[x for x in o if x["account_code"] in g["rows"]]
    truth={(row,role+"_period"):v for row,roles in g["rows"].items() for role,v in roles.items()}
    seen=set();correct=set();duplicates=0
    for x in sample:
        key=x["account_code"],x["numeric_role"]
        if key in seen:duplicates+=1;continue
        seen.add(key)
        if truth.get(key)==x["literal"] and x["statement_financial_year"]==g["fiscal_year"] and x["fund"]==g["fund"]:correct.add(key)
    n=len(correct);p=len(sample);r=len(truth)
    return {"independent_scope":"physical page 47; first two populated codes; only current/prior period amounts",
            "source_sha256":g["source_sha256"],"gold_sha256":sha(graw),"pdf_page":g["page"],"matches":n,
            "predictions_in_sample":p,"annotations":r,"precision":n/p if p else None,
            "recall":n/r,"f1":2*n/(p+r),"correct_annotated_two_amount_rows":sum(all((k,role+"_period") in correct for role in v) for k,v in g["rows"].items()),
            "annotated_rows":len(g["rows"]),"duplicate_predictions":duplicates,"all_candidate_cells_unscored":len(o)-p,
            "visible_structure_availability":dict(states),"canonical_admissions":0,
            "runtime_seconds":round(time.monotonic()-started,4),"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
if __name__=="__main__":print(json.dumps(score(*sys.argv[1:]),indent=2))
