"""Jurisdiction-neutral projection over existing reviewed graph witnesses."""
from graph31 import evaluate
from graph33 import explore, compare_claims
from itertools import combinations
import json
REQUIRED={'fir':3,'case':4,'go':4}
def scoped(a):
    typ=a.get('kind')
    dims=a.get('scope',[])
    return (typ not in REQUIRED or
            len(dims)==REQUIRED[typ] and all(isinstance(x,str) and x.strip() for x in dims))
def resolve(d,q,mode='review'):
    nodes=d['nodes'];facts=d.get('facts',[]);edges=d.get('edges',[])
    seed=q['seed']; op=q['op']
    if seed not in nodes or not scoped(nodes[seed]):return None
    def fs(s,p):
        return [v for v in facts if v['subject']==s and v['predicate']==p and v.get('proof')]
    def one(r):
        if not r:return None
        sig={json.dumps(x['value'],sort_keys=True) for x in r}
        if len(sig)!=1:return None
        return r[0]['value'],sorted({e for x in r for e in x['proof']})
    if op=='field':return one(fs(seed,q['predicate']))
    if op=='range':
        lo,hi=[one(fs(seed,k)) for k in q['predicates']]
        if lo and hi and lo[0]<=hi[0]:return [lo[0],hi[0]],sorted(set(lo[1]+hi[1]))
        return None
    if mode=='direct':return None
    if op=='identity':
        peer=q['peer']
        if peer not in nodes or not scoped(nodes[peer]):return None
        small={n:nodes[n] for n in (seed,peer)}
        if evaluate(small,[],[['id','identity',[seed,peer],True]])[0][1] is True:
            if all(small[n].get('proof') for n in small):
                return True,sorted({p for n in small for p in small[n]['proof']})
        return None
    if op in {'conflict','separate'}:
        cand=fs(seed,q['predicate'])
        if op=='separate':
            other=fs(seed,q['other'])
            if len(cand)==len(other)==1 and cand[0]['scope']==other[0]['scope'] and compare_claims(cand[0],other[0])=='different_subject_or_predicate':
                return 'different_predicates',sorted(set(cand[0]['proof']+other[0]['proof']))
            return None
        pairs=[(a,b) for a,b in combinations(cand,2) if a['mode']==b['mode']
               and compare_claims(a,b).startswith(('possible_','independent_'))]
        sel={json.dumps(x['value'],sort_keys=True):x['value'] for p in pairs for x in p}
        if len(sel)>1:return [v for _,v in sorted(sel.items())],sorted({e for p in pairs for x in p for e in x['proof']})
        return None
    admitted=[(u,p,v,w) for u,p,v,w in edges if w and u in nodes and v in nodes and scoped(nodes[u]) and scoped(nodes[v])]
    reachable,_,_=explore(nodes,admitted,seed,4)
    hits=[(k[1],paths) for k,paths in reachable.items() if k[0]==q['edge']]
    if not hits:return None
    vals=[];proof=set()
    for target,paths in hits:
        row=one(fs(target,q['predicate']))
        if not row:continue
        value,witness=row;vals.append(value)
        proof.update(witness)
        proof.update(x for path in paths for _,_,_,ids in path for x in ids)
    unique={json.dumps(v,sort_keys=True):v for v in vals}
    if not unique or (not q.get('many') and len(unique)!=1) or len(vals)!=len(hits):return None
    return ([v for _,v in sorted(unique.items())] if q.get('many') else vals[0]),sorted(proof)
