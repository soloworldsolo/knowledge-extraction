"""Score only the independently annotated sample; write aggregates, not literals."""
import hashlib, json
from collections import Counter
from pathlib import Path
from gazette_native import assess, folded

GOLD_SHA="e02e7db0d5c0071cbb16d38649a156642adf5b273406c7331d6e80689ae7b763"
FREEZE_SHA="ee48b916a3e50d154c20533dbc11aefa01a0be128ee15fccf3baf7330ab93584"

def score(pdf_path,gold_path):
    gold_raw=Path(gold_path).read_bytes()
    assert hashlib.sha256(gold_raw).hexdigest()==GOLD_SHA
    assert hashlib.sha256(Path(__file__).with_name('gazette_native.py').read_bytes()).hexdigest()==FREEZE_SHA
    gold=json.loads(gold_raw)
    predictions, physical=assess(pdf_path,gold['pdf_sha256'],gold['physical_page'])
    first=(4,5)  # Visually attested physical rows after three printed header rows.
    assert len(first)==len(gold['rows'])
    wanted={(ri,c+1):(gold['columns'][c],v)
            for ri,row in zip(first,gold['rows']) for c,v in enumerate(row)}
    scoped=[r for r in predictions if r['row_ordinal_in_grid'] in first and 
            r['column_as_printed'] <= len(gold['columns'])]
    strict=Counter()
    diagnostic=Counter()
    classification=Counter()
    for p in scoped:
        key=(p['row_ordinal_in_grid'],p['column_as_printed'])
        kind,value=wanted.get(key,(None,None))
        if kind==p['field']:
            classification[key]+=1
            if p['literal']==value:strict[key]+=1
            if folded(p['literal'])==folded(value):diagnostic[key]+=1
    def stats(z):
        hits=sum(v==1 for v in z.values())
        return {'matched':hits,'predictions':len(scoped),'annotations':len(wanted),
                'precision':hits/len(scoped) if scoped else None,'recall':hits/len(wanted) if wanted else None,
                'f1':2*hits/(len(scoped)+len(wanted)) if scoped or wanted else None,
                'complete_annotated_six_field_rows':sum(all(z[i,c+1]==1 for c in range(len(gold['columns']))) for i in first),
                'annotated_rows':len(gold['rows'])}
    return {'scope':'independent rendered-gold sample, first two physical data rows and only columns 1–6; cannot generalize to whole record',
            'source_sha256':gold['pdf_sha256'],'physical_page':gold['physical_page'],
            'freeze_sha256':FREEZE_SHA,'gold_sha256':GOLD_SHA,'authority_schema_strict':stats(strict),
            'authority_schema_whitespace_diagnostic':stats(diagnostic),
            'field_role_classification':stats(classification),
            'other_arms':'KE-013, explicit-label and combined not executed; no eligible canonical revision and only schema native contract evaluated',
            'canonical_eligibility_changed':False}

if __name__=='__main__':
    import sys
    print(json.dumps(score(*sys.argv[1:]),indent=2))
