"""Frozen starter-panel scoring. Never imports or dispatches a model."""
import collections, hashlib, json, pathlib, sys
import boundary_filter as b
D=pathlib.Path(__file__).resolve().parent
PACKET='681e7875807c8e181ddadc55b44b5335bddcb6d6e1fd3dfec59993cd91c5864e'
ARMS={'original':['person name','organization','official title or occupational designation'],
      'short':['person name','organization','job title']}
def load_packet():
    raw=(D/'frozen-first-packet.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PACKET:raise ValueError('independent panel seal changed')
    docs=json.loads(raw)
    counts=collections.Counter(x['label'] for q in docs for x in q['selected_references'])
    if len(docs)!=5 or len({r['pdf_sha256'] for r in docs})!=4 or counts!={'person':17,'organization':32,'designation':24}:
        raise ValueError('independent panel roster changed')
    return docs
def slicecheck(text,lo,hi,quote):
    if type(lo)is not int or type(hi)is not int or not 0<=lo<hi<=len(text) or text[lo:hi]!=quote:
        raise ValueError('incorrect original-source span')
def measure(p,g):
    hits=len(p&g)
    return {'gold':len(g),'predicted':len(p),'correct':hits,
            'precision':hits/len(p) if p else None,'recall':hits/len(g) if g else None,
            'f1':2*hits/(len(p)+len(g)) if p or g else None}
def score(packet,runs):
    output={}
    for arm,labels in ARMS.items():
        model_to_field=dict(zip(labels,['person','organization','designation']))
        cases=runs.get(arm)
        if not isinstance(cases,list) or len(cases)!=len(packet):raise ValueError('incomplete results')
        P=set();G=set();B=set();F=set();reason=collections.Counter()
        for idx,(q,emitted) in enumerate(zip(packet,cases)):
            text=q['native_text']; o=q['scope_start']
            if q['scope_end']-o!=len(text):raise ValueError('scope length drift')
            for r in q['selected_references']:
                a,z=r['start']-o,r['end']-o;slicecheck(text,a,z,r['literal'])
                G.add((idx,a,z,r['label']))
            for r in emitted['rows']:
                a,z=r['start'],r['end'];slicecheck(text,a,z,r['literal'])
                if r['source_key']!=[q['pdf_sha256'],q['physical_page'],q['native_page_sha256'],o+a,o+z]:
                    raise ValueError('wrong document, page, digest or offsets')
                label=model_to_field[r['model_label']]; k=(idx,a,z,label)
                if k in P:raise ValueError('duplicate emitted key')
                if not .5<=r['score']<=1:raise ValueError('score outside approved output range')
                P.add(k)
                if label=='person':
                    why=b.reviewed_boundary(text,a,z)
                    if why is None:B.add(k)
                    else:reason[why]+=1
                    if b.promote(text,a,z,r['score']):F.add(k)
        m={k:measure({x for x in P if x[3]==k},{x for x in G if x[3]==k}) for k in ['person','organization','designation']}
        for name,picks in [('person_boundary_only',B),('person_frozen_precision_filter',F)]:
            m[name]=measure(picks,{x for x in G if x[3]=='person'})
        m['boundary_abstentions']=dict(reason)
        m['inference_s']=sum(e['elapsed_s'] for e in cases)
        output[arm]=m
    return output
if __name__=='__main__':
    packet=load_packet()
    if sys.argv[1:]==['--self-test']:
        empty={arm:[{'rows':[],'elapsed_s':0} for _ in packet] for arm in ARMS}
        x=score(packet,empty)
        assert x['original']['person']['gold']==17
        assert x['short']['designation']['gold']==24
        assert b.reviewed_boundary('PW-2 and Mira Sen',0,4)=='witness_marker'
        assert b.reviewed_boundary('Asha Roy and Dr. Mina Rai',0,8) is None
        assert b.reviewed_boundary('Mr.K. Lal',0,9)=='attached_title_or_role'
        assert not b.promote('Asha Roy',0,8,.7999) and b.promote('Asha Roy',0,8,.8)
        try:slicecheck('Asha',0,4,'Ashi')
        except ValueError:pass
        else:raise AssertionError('incorrect source slice admitted')
        print('PASS: untouched 17/32/24 starter, source offsets, role/id holds and fixed score')
    elif sys.argv[1:]==['--score']:
        r=json.loads((D/'run-receipt.json').read_text())
        if r.get('eligible') is not True:raise ValueError('interrupted run remains unscored')
        x=json.loads((D/'fresh-predictions.json').read_text())
        print(json.dumps({'comparison':score(packet,x),'resources':r},indent=2))
    else:raise SystemExit('model-free --self-test or --score only')
