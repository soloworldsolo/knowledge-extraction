"""Source-based observation adapter. No inference, publication, or approval."""
import re,hashlib,collections
from contextual import derive
from extract29 import ACTION,DATE
from primitive36 import resolve
def sha(text):return hashlib.sha256(text.encode()).hexdigest()
CASE={'case_identifier','case_number','current_case','prior_case'}
def canonical_type(k):return 'case' if k in CASE else {'fir_crime':'fir','government_order':'go'}.get(k,k)
def ref(z,a,b,typ,literal=None):
    t=z['text']; assert 0<=a<b<=len(t) and (literal is None or t[a:b]==literal)
    return dict(document_id=z['source'],revision_id=z['source'],physical_page=z['page'],page_digest=z['digest'],start=a,end=b,literal=t[a:b],type=typ)
def observations(P):
    out={}
    def add(k,p,a,b,method,norm=None):
        z=P[p]; rr=ref(z,a,b,k);f=(p,a,b,k)
        if f not in out:
            out[f]=dict(rr,page_key=p,method=method,normalized=norm,
                        identity_scope=None,context_binding=None,unresolved=['record_scope','semantic_role'],approved=False)
    for k,z in P.items():
        t=z['text'];env=dict(document_id=z['source'],revision_id=z['source'],physical_page=z['page'],text_sha256=z['digest'],text=t,extraction_status='extracted_unverified')
        assert sha(t)==z['digest']
        d=derive(env,expected_binding=(env['document_id'],env['revision_id'],env['physical_page'],env['text_sha256']),contextual=False)
        for r in d['observations']:
            add(canonical_type(r['category']),k,r['char_start'],r['char_end'],r['rule_id'],r.get('normalized'))
        for m in DATE.finditer(t):add('date',k,*m.span(),'sk029.date')
        for m in ACTION.finditer(t):add('event',k,*m.span(),'sk029.event_trigger')
    return list(out.values())

def cid(s):
    m=re.search(r'(\d+)\s*(?:of|/)\s*(\d{4})(?!\d)',s,re.I)
    return '/'.join(m.groups()) if m else None
def proof_of(r):return f"{r['page_key']}@{r['start']}:{r['end']}"
def graph(P,rows,financial=None,reviewed=False):
    by=collections.defaultdict(list)
    for r in rows:by[r['page_key']].append(r)
    E={proof_of(r):r for r in rows};d=dict(nodes={},facts=[],edges=[])
    def witness(p,a,b):
        r=dict(ref(P[p],a,b,'structural_witness'),page_key=p)
        k=proof_of(r);E[k]=r;return k
    def wm(p,m):return witness(p,*m.span())
    def n(k,typ,kind=None,scope=(),val=None):
        d['nodes'][k]=dict(type=typ,kind=kind,scope=scope,value=val)
    def f(k,p,val,*w):
        d['facts'].append(dict(subject=k,predicate=p,value=val,proof=w,scope=k,mode='printed',root='document-recital',independent=False))
    def e(a,p,b,*w):d['edges'].append((a,p,b,w))
    def put(q,r,slot,scope=None):
        r['context_binding']=dict(role=slot,proof=list(q));r['identity_scope']=scope
        r['unresolved']=['canonical_admission','independent_corroboration'] if scope else ['identity_scope','canonical_admission']
    def unique(rs):
        v={cid(x['literal']) for x in rs if cid(x['literal'])}
        return (next(iter(v)),rs) if len(v)==1 else (None,rs)
    for family in ('w','n'):
        p=family+'1'; t=P[p]['text']; pz=family+'11';ft=P[pz]['text']
        hea=re.search(r'(?im)^[ \t]*(?:IN THE|BEFORE THE)[^\n]*(?:HIGH COURT|BENCH)[^\n]*$',t)
        prayer=re.search(r'(?is)\bPRAYER\s*:[\s\S]{1,600}?(?=\n[ \t]*(?:For Appellant|JUDGMENT)|\Z)',t)
        limit=prayer.start() if prayer else min(len(t),1300)
        app=[r for r in by[p] if r['type']=='case' and r['end']<=limit and re.search(r'\bCrl\.\s*A\.',r['literal'],re.I)]
        av,app=unique(app)
        if not hea or not av:continue
        # Local issue identity is revision-pinned; no cross-document merge.
        scope=['native-edition:'+P[p]['source'],' '.join(hea[0].split()),'criminal appeal',av[-4:]]
        n(family+'a','Appeal','case',scope,av); f(family+'a','identifier',av,proof_of(app[0]),wm(p,hea))
        for rr in app:put([wm(p,hea)],rr,'printed_appellate_identifier',scope)
        for dt in by[p]:
            if dt['type']!='date' or dt['start']>limit:continue
            lab=re.search(r'\b(?P<role>Dated|Pronounced\s+On)\s*:\s*$',t[max(0,dt['start']-60):dt['start']],re.I)
            if lab:
                role='pronouncement' if lab['role'].lower().startswith('pronounced') else 'printed_header_date'
                f(family+'a',role,dt['literal'],proof_of(dt),witness(p,dt['start']-len(lab[0]),dt['end']))
                put([proof_of(dt)],dt,role)
        Tr=None;tv=None
        if prayer and re.search(r'\bset\s+aside\b',prayer[0],re.I) and re.search(r'\bjudgment\b',prayer[0],re.I):
            trial=[r for r in by[p] if r['type']=='case' and prayer.start()<=r['start']<r['end']<=prayer.end()
                   and re.match(r'C\s*\.\s*C\.',r['literal'],re.I)]
            tv,trial=unique(trial)
            if tv:
                Tr=family+'t'
                scope2=['native-edition:'+P[p]['source'],'described trial jurisdiction','calendar case',tv[-4:]]
                # Link within this edition; the exact printed court is in the
                # prayer witness, not resolved as a globally normalized court.
                n(Tr,'Trial','case',scope2,tv);f(Tr,'identifier',tv,proof_of(trial[0]),wm(p,prayer))
                e(Tr,'appealed_as',family+'a',proof_of(app[0]),wm(p,prayer))
                f(family+'a','express_trial_target',tv,proof_of(app[0]),proof_of(trial[0]),wm(p,prayer))
                for rr in trial:put([wm(p,prayer)],rr,'prayer_explicit_trial_target',scope2)
        # Explicit respondent block only; "Inspector" in a body paragraph or a
        # neighbouring agency-file number cannot supply FIR authority.
        cap=re.search(r'(?im)Inspector of Police,\s*(?P<unit>[A-Za-z][A-Za-z \-]{3,80}(?:Station|Unit)),\s*(?P<place>[A-Za-z]+)\.\s*\((?P<fir>Crime\s+No\.\s*\d+\s+of\s+\d{4})\)\s*\.{2,}\s*Respondent',t[:limit])
        if cap:
            matches=[r for r in by[p] if r['type']=='fir' and (r['start'],r['end'])==cap.span('fir')]
            if len(matches)==1:
                rr=matches[0]; val=cid(rr['literal'])
                sf=['native-edition:'+P[p]['source'],cap['unit']+', '+cap['place'],val[-4:]]
                unit=witness(p,*cap.span('unit'));n(family+'f','FIR','fir',sf,val)
                f(family+'f','registration_authority',cap['unit']+', '+cap['place'],proof_of(rr),unit,wm(p,cap))
                if Tr:e(family+'f','proceeded_as',Tr,proof_of(rr),wm(p,cap),wm(p,prayer))
                put([wm(p,cap)],rr,'printed_respondent_fir',sf)
        # Existing generic merits edge requires a same-edition repeated docket
        # or an explicit reviewed procedural bridge, never a neighbouring case.
        disp=re.search(r'\b(?:appellant|appellants)\s+(?:is|are)\s+acquitted\s+(?:of|from)\s+all(?:\s+the)?\s+charges\b',ft,re.I)
        if disp:
            hs=[r for r in by[pz] if r['type']=='case' and r['start']<180 and cid(r['literal'])==av]
            tail=re.search(r'\bin\s+(C\.C\.No\.\s*\d+\s*(?:of|/)\s*\d{4})',ft[disp.end():disp.end()+130],re.I)
            if hs or (reviewed and Tr and tail and cid(tail[1])==tv):
                nf=family+'d'; n(nf,'Final')
                e(family+'a','merits_record',nf,proof_of(app[0]),proof_of(hs[0]) if hs else witness(pz,disp.end()+tail.start(),disp.end()+tail.end()),wm(pz,disp))
                f(nf,'disposition','acquitted',wm(pz,disp))
    if financial:
        for r in financial:
            key='shop'+r['shop']
            n(key,'FinancialRow');f(key,'listed_monthly_upset',r['numeric'],*r['proof'])
            E.update(r['witnesses'])
        z=P['T77']; h=re.search(r'Tender Reference Number:\s*(?P<id>[A-Z]\d+\s*/\s*\d+\s*/\s*\d{4})\s+Dated:\s*(?P<day>\d{2}-\d{2}-\d{4})',z['text'])
        if h:
            n('tender','Tender')
            f('tender','printed_reference',[''.join(h['id'].split()),h['day']],wm('T77',h))
    return d,E
