"""Offline SK-031 proof graph. Inputs are pre-grounded, provisional observations."""
from collections import defaultdict, deque
from datetime import date
from decimal import Decimal

def evaluate(atoms, links, queries, bare=False):
    def key(a):
        if bare:return (a['kind'], a['value'].casefold())
        sc=a.get('scope')
        return (a['kind'],tuple(sc),a['value'].casefold()) if sc and a['kind'] not in {'person','organization','designation'} else None
    graph=defaultdict(list)
    for a,b,e in links:
        if a in atoms and b in atoms and e in atoms:
            graph[a].append((b,e))
    def path(a,b):
        q=deque([(a,[a])]);seen={a}
        while q:
            node, proof=q.popleft()
            for nxt,w in graph.get(node,()):
                if nxt==b:return proof+[w,nxt]
                if nxt not in seen:seen.add(nxt);q.append((nxt,proof+[w,nxt]))
    out=[]
    for q in queries:
        ident,op,ids=q[:3]; a=[atoms.get(x) for x in ids]
        if any(x is None for x in a):out.append((ident,None,'missing_atoms',[]));continue
        result=None;proof=list(ids)
        if op=='identity':
            x,y=map(key,a); result=True if x is not None and x==y else None
        elif op=='route':
            proof=path(*ids) or []; result=True if proof else None
        elif op=='days':
            x,y=a
            if x.get('date_basis') and y.get('date_basis') and x.get('record') and x['record']==y.get('record') and x.get('role')!=y.get('role'):
                n=(date.fromisoformat(y['value'])-date.fromisoformat(x['value'])).days
                if n>=0:result=n
        elif op=='total':
            keys=[(x.get('record'),x.get('currency'),x.get('unit'),x.get('role')) for x in a]
            if len(set(keys))==1 and all(keys[0]) and len({x.get('item') for x in a})==len(a) and all(x.get('item') for x in a):
                result=str(sum((Decimal(x['value']) for x in a),Decimal(0)))
        elif op=='conflict':
            x,y=a
            fields=('record','role','unit','currency','edition','status')
            if all(x.get(k) and x[k]==y.get(k) for k in fields) and x['status']=='stated_record' and x['value']!=y['value'] and x['source']==y['source'] and x['page']==y['page'] and (x['start'],x['end'])!=(y['start'],y['end']):
                result='review_conflict'
        elif op=='corroboration':
            x,y=a
            kk=[key(x),key(y)]
            if kk[0] is not None and kk[0]==kk[1] and x['source']!=y['source'] and x.get('independent_origin') and y.get('independent_origin') and x['independent_origin']!=y['independent_origin']:
                result=True
        # Explicitly no fallback based on proximity, current/cited wishes,
        # chronology alone, actor names, or statement status.
        out.append((ident,result,'derived' if result is not None else 'not_proven',proof if result is not None else []))
    return out
