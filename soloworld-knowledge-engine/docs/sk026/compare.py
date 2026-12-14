"""Strict, exact-span comparison on the disclosed SK-025 panel. Does not import a model."""
import collections, hashlib, json, math, pathlib, sys
D=pathlib.Path(__file__).resolve().parent
LABELS={'person name':'person','organization':'organization','official title or occupational designation':'designation'}
THRESHOLD=0.5
A_MAP={'JUDGE':'person','LAWYER':'person','OTHER_PERSON':'person','WITNESS':'person','COURT':'organization','ORG':'organization'}
INPUTS={
 'panel.json':'e84c26ebc9530220052febd14992576c493dd31e9d77824c134b38fa47e5e41a',
 'gold.json':'177c9ef5fcacf731c426ad117926ab3ca77c87d98e3f40d8b985a06eb27e7138',
 'saved-opennyai.json':'4f54ead9c2293e9a2cd166a941c28757072134de6541204559e0e4856ecf3dc4',
}
def digest(data):return hashlib.sha256(data).hexdigest()
def frozen():
    out=[]
    for n,h in INPUTS.items():
        b=(D/n).read_bytes()
        if digest(b)!=h:raise ValueError('frozen input digest mismatch: '+n)
        out.append(json.loads(b))
    if len(out[0])!=26 or len({p['pdf_sha256'] for p in out[0].values()})!=6:raise ValueError('frozen roster mismatch')
    return out
def validate(sid,t,r):
    a,b=r['start'],r['end']
    if type(a)is not int or type(b)is not int or not 0<=a<b<=len(t) or t[a:b]!=r['literal']:
        raise ValueError('incorrect native source binding in '+sid)
    return a,b
def collect(panel,rows,kind):
    if set(panel)!=set(rows):raise ValueError('incomplete or foreign scopes')
    result=set();dups=0;verified=0
    for sid,p in panel.items():
        source=p['text']
        entries=rows[sid] if kind=='gold' else rows[sid]['rows']
        for r in entries:
            a,b=validate(sid,source,r);verified+=1
            if kind=='gold':
                if r['page_start']!=p['page_start']+a or r['page_end']!=p['page_start']+b:raise ValueError('wrong physical page offsets')
                label=r['label']
            elif kind=='A':label=A_MAP.get(r['native_label'])
            else:
                score=r['score']
                if type(score) not in (float,int) or not math.isfinite(score) or not THRESHOLD<=score<=1: raise ValueError('invalid fixed-threshold candidate')
                label=LABELS[r['model_label']]
                if r['source_key'] != [p['pdf_sha256'],p['physical_page'],p['native_text_sha256'],p['page_start']+a,p['page_start']+b]:
                    raise ValueError('wrong source, page, digest, or offsets')
            if label in LABELS.values():
                key=sid,a,b,label
                dups+=key in result
                result.add(key)
    return result,dups,verified
def frac(a,b):return a/b if b else None
def identical_base(x):return x[:3]
def counts(P,G):
    correct=len(P&G)
    errors=collections.Counter()
    for sid,a,b,label in P-G:
        if any((sid,a,b)==x[:3] for x in G):
            errors['exact_span_wrong_category']+=1
        elif any(sid==s and label==k and max(a,x)<min(b,y) for s,x,y,k in G):
            errors['same_category_boundary_error']+=1
        elif any(sid==s and max(a,x)<min(b,y) for s,x,y,k in G):
            errors['cross_category_overlap']+=1
        else:errors['no_reference_overlap']+=1
    return {'predictions':len(P),'gold':len(G),'exact_correct':correct,'precision':frac(correct,len(P)),
            'recall':frac(correct,len(G)),'f1':frac(2*correct,len(P)+len(G)), 'errors':dict(errors)}
def compare(A,B,G):
    o={}
    for label in (*LABELS.values(),'micro'):
        keep=lambda S:{x for x in S if label=='micro' or x[3]==label}
        a,b,g=map(keep,(A,B,G))
        o[label]={'A_saved_OpenNyAI':counts(a,g),'B_GLiNER':counts(b,g),'C_exact_union':counts(a|b,g),
                  'agreed_predictions':len(a&b),'agreed_correct':len(a&b&g),
                  'unique_correct_A':len((a-b)&g),'unique_correct_B':len((b-a)&g),
                  'previous_A_misses':len(g-a),'A_misses_recovered_by_B':len((g-a)&b)}
    groups=collections.defaultdict(set)
    for x in A|B:groups[x[:3]].add(x[3])
    return {'by_category':o,'same_exact_span_multiple_labels_union':sum(len(x)>1 for x in groups.values()),
            'cross_model_conflicts_same_exact_span':len({x[:3] for x in A for y in B if x[:3]==y[:3] and x[3]!=y[3]})}
def self_test():
    P,G,A=frozen();g,gd,gv=collect(P,G,'gold');a,ad,av=collect(P,A,'A')
    r=compare(a,set(),g)
    assert [r['by_category'][k]['A_saved_OpenNyAI']['exact_correct'] for k in LABELS.values()]==[41,7,0]
    assert [r['by_category'][k]['A_saved_OpenNyAI']['gold'] for k in LABELS.values()]==[108,35,39]
    assert r['by_category']['person']['previous_A_misses']==67 and gd==ad==0
    g={('x',0,2,'person'),('x',3,5,'organization'),('x',6,8,'designation')}
    a={('x',0,2,'person'),('x',3,5,'person')}
    b={('x',0,2,'person'),('x',3,5,'organization'),('x',6,9,'designation')}
    r=compare(a,b,g)
    assert r['cross_model_conflicts_same_exact_span']==1 and r['same_exact_span_multiple_labels_union']==1
    assert r['by_category']['organization']['A_misses_recovered_by_B']==1
    assert r['by_category']['designation']['B_GLiNER']['errors']=={'same_category_boundary_error':1}
    try:validate('x','AB',{'start':0,'end':1,'literal':'B'})
    except ValueError:pass
    else:raise AssertionError('invalid source binding')
    print('PASS: frozen A reproduces 41/108 people, 7/35 organizations, 0/39 titles; mock union/conflict/offset controls')
def score():
    p,gold,a0=frozen()
    root=json.loads((D/'run-receipt.json').read_text())
    if root.get('eligible') is not True:raise ValueError('interrupted run is unscored')
    g,gd,gv=collect(p,gold,'gold');a,ad,av=collect(p,a0,'A')
    b,bd,bv=collect(p,json.loads((D/'gliner-predictions.json').read_text()),'B')
    print(json.dumps({'comparison':compare(a,b,g),'duplicate_counts':{'A':ad,'B':bd},'native_bindings_audited':{'A':av,'B':bv},
                      'incorrect_source_bindings':0,'resources':root},indent=2))
if __name__=='__main__':
    if sys.argv[1:]==['--self-test']:self_test()
    elif sys.argv[1:]==['--score']:score()
    else:raise SystemExit('use --self-test or --score; no model execution entry point')
