"""Join the private match-index sets, then emit only aggregate research metrics."""
import argparse
import csv
import itertools
import json
from pathlib import Path

PACK_SCOPE=("fir_crime","cnr")
FIELDS=("act_section","case_identifier","cnr","current_case","date","department","designation",
        "exhibit_document","fir_crime","government_order","money","prior_case","property_identifier",
        "quantity","survey_number","tender_contract","time")


def read(p): return json.loads(p.read_text())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("results","private"): p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    arms={c:{} for c in ("heldout","historical")}
    for file in a.results.glob("*.json"):
        j=read(file)
        if "arm" in j:
            arms[j["cohort"]][j["arm"]]=j
    assert len(arms["heldout"])==4 and len(arms["historical"])==5
    summary={"freeze":{"commit":"e681e5fc4a1108f48a44ab91352e99a6e75d1fe3",
                       "heldout_sha256":"67fbf3bd441650fa968f90357ab28da4030e0b919f09611d1127e7057a2ce202"},
             "heldout_combined":{"qualified":False,"reason":"No archived KE-010 anchor-only predictions exist on these sealed fictional pages."},
             "existing_regression":{"passed":211,"expected_warnings":1,"new_model_calls":0},"cohorts":{}}
    for cohort,results in arms.items():
        summary["cohorts"][cohort]={}
        root=summary["cohorts"][cohort]
        for mode,sc in [("strict","strict"),("diagnostic","diagnostic_whitespace")]:
            match_sets={arm:set(read(a.private/f"{cohort}-{arm}.json")[mode]) for arm in results}
            root[mode]={"arms":{}}
            for arm,res in results.items():
                stat=res[sc]
                assert len(match_sets[arm])==stat["matched"]
                old=match_sets["v2"];out=match_sets[arm]
                entry={k:stat[k] for k in ("truth","predicted","matched","precision","recall","f1","unmatched_predictions","missed")}
                entry.update(retained_vs_v2=len(old&out),new_vs_v2=len(out-old),lost_vs_v2=len(old-out),
                    extraction_ms=res["extraction_ms"],peak_process_rss_mib=res["peak_process_rss_mib"],
                    incorrect_category_exact_span=sum(stat["incorrect_category_exact_span"].values()),
                    bad_bindings=res["bad_bindings"],ownership_claims=res["ownership_claims"],
                    approvals=res["approvals"],eligibility_bypasses=res["eligibility_bypasses"],
                    duplicate_deterministic_occurrences=res["duplicate_deterministic_occurrences"])
                root[mode]["arms"][arm]=entry
            root[mode]["overlap"]={f"{x}+{y}":len(match_sets[x]&match_sets[y]) for x,y in itertools.combinations(sorted(results),2)}
    metrics=arms["heldout"]["ke012"]["strict"]["by_category"]
    summary["category_decisions"]={}
    for cat in FIELDS:
        j=metrics.get(cat,{})
        passed=(j.get("precision") or 0)>=.95 and (j.get("recall") or 0)>=.95
        summary["category_decisions"][cat]={"heldout_precision":j.get("precision"),"heldout_recall":j.get("recall"),
             "met_fictional_sample_target":passed,"decision":("preserve_existing_qualified_narrow_behavior" if cat in PACK_SCOPE else
                  "met_this_sample_remains_research_only" if passed else "not_qualified_remains_research_only")}
    (a.results/"aggregate.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
    with (a.results/"category-comparison.csv").open("w",newline="") as out:
        w=csv.writer(out,lineterminator="\n")
        w.writerow(("cohort","scoring","arm","category","references","predictions","matches","precision","recall","f1","unmatched","missed"))
        for c,ms in arms.items():
            for k,j in sorted(ms.items()):
                for mode in ("strict","diagnostic_whitespace"):
                    for cat,s in sorted(j[mode]["by_category"].items()):
                        w.writerow((c,mode,k,cat, *(s[f] for f in ("truth","predicted","matched","precision","recall","f1","unmatched_predictions","missed"))))
    print(json.dumps(summary["category_decisions"],sort_keys=True))


if __name__=="__main__":
    main()
