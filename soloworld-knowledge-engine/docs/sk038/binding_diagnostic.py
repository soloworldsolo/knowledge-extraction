"""Exact receipt grammar. Scope means this document edition, never global identity."""
import re,collections
from ids38 import proposals
from primitive36 import resolve

def scan(P,rows,edition):
    d=dict(nodes={},facts=[],edges=[]); proof={}
    ix=collections.defaultdict(list)
    for r in rows:ix[r['page_key']].append(r)
    def w(k,a,b):
        z=P[k];assert 0<=a<b<=len(z['text'])
        id=f'{k}@{a}:{b}';proof[id]=dict(page_key=k,document=z['source'],revision=z['source'],page=z['page'],page_digest=z['digest'],start=a,end=b,literal=z['text'][a:b]);return id
    def fact(s,p,v,*ids):
        d['facts'].append(dict(subject=s,predicate=p,value=v,proof=ids,scope=s,root=edition,mode='printed',independent=False))
    def node(key,typ,kind=None,scope=(),value=None):
        d['nodes'][key]=dict(type=typ,kind=kind,scope=scope,value=value)
    def edge(a,p,b,*ids):d['edges'].append((a,p,b,ids))
    def mspan(k,m):return w(k,*m.span())
    def val(r):
        if isinstance(r.get('normalized'),str) and re.fullmatch(r'\d+/\d{4}',r['normalized']):return r['normalized']
        m=re.search(r'(\d+)\s*(?:/|of)\s*(\d{4})',r['literal'],re.I)
        return '/'.join(m.groups()) if m else None
    def kind(r):
        if r.get('form') in {'appeal','trial'}:return r['form']
        if re.match(r'Crl\.?\s*A\.?(?!\w)|Criminal Appeal',r['literal'],re.I):return 'appeal'
        if re.match(r'(?:C\.?\s*C\.?|S\.?\s*[CT]\.?)\s*No',r['literal'],re.I):return 'trial'
    hdr=None;group={};trials=set();fkeys=set();firm=[]
    # A visible trial/appeal caption and direct procedural text must be
    # inside the same pinned edition. A parenthetical alone supplies no scope.
    for k,p in P.items():
        t=p['text']
        for m in re.finditer(r'\b(?P<fir>Crime\s+No\.\s*\d+\s*(?:/|of)\s*\d{4})\s+(?:was\s+)?registered\s+(?:at|by|with)\s+(?P<office>[A-Za-z][A-Za-z \-]{2,100}(?:Police Station|Unit))\b',t,re.I):
            rr=[r for r in ix[k] if r['type']=='fir' and (r['start'],r['end'])==m.span('fir')]
            if len(rr)==1 and val(rr[0]):
                f=val(rr[0]);key='fir:'+f+':'+m['office']
                node(key,'FIR','fir',[edition,m['office'],f.split('/')[-1]],f);fact(key,'registration_authority',m['office'],mspan(k,m))
                fkeys.add(key);firm.append((key,k,mspan(k,m)))
        if hdr is not None:continue
        court=re.search(r'(?im)^[ \t]*(?:(?:IN THE|BEFORE THE)[^\n]*?(?:HIGH COURT|BENCH)[^\n]*|[A-Za-z][A-Za-z \-]{2,70}(?:Appeals Court|High Court))[ \t]*$',t)
        if not court:continue
        a=re.search(r'(?im)^[ \t]*(?:PRAYER\s*:|JUDGMENT[ \t]*$|(?:This|These|The present)\s+(?:criminal\s+)?appeals?\b)',t[court.end():])
        cuto=court.end()+a.start() if a else min(len(t),court.end()+650)
        bench=' '.join(court[0].split())
        for r in ix[k]:
            if r['type']!='case' or kind(r)!='appeal' or r['end']>cuto or not val(r):continue
            a1,b1=r.get('quote',[r['start'],r['end']])
            st=t.rfind('\n',0,a1)+1;en=t.find('\n',b1);en=len(t) if en<0 else en
            if t[st:a1].strip() or t[b1:en].strip():continue
            id=val(r);key='appeal:'+id
            if key not in group:
                node(key,'Appeal','case',[edition,bench,'appeal',id.split('/')[-1]],id)
                fact(key,'identifier',id,w(k,a1,b1),mspan(k,court));group[key]=w(k,a1,b1)
        if group:hdr=(k,bench,cuto)
    if hdr:
        k,bench,end=hdr;t=P[k]['text']
        for r in ix[k]:
            if r['type']!='date' or r['end']>end:continue
            l=t.rfind('\n',0,r['start'])+1
            m=re.fullmatch(r'\s*(Pronounced(?:\s+On)?|Date\s+of\s+Judgment|Judgment\s+Date|Dated)\s*:\s*',t[l:r['start']],re.I)
            if len(group)==1 and m:
                role='pronouncement' if m[1].lower().startswith('pronounced') else 'printed_judgment_date'
                fact(next(iter(group)),role,r['literal'],w(k,l,r['end']))
        # Explicit respondent block: preserve authority as an attribute of
        # the scoped FIR, never a court inferred from a party name.
        for m in re.finditer(r'(?im)(?:Inspector of Police,|Inspector of Police\s+)[ \t\r\n]*(?P<office>[A-Za-z][A-Za-z \t]{2,90}(?:Police Station|Unit)),?[ \t\r\n]*(?:[A-Za-z]+\.?[ \t\r\n]+)?\((?P<fir>Crime\s+No\.\s*\d+\s*(?:/|of)\s*\d{4})\)[ \t.]*Respondent',t[:end]):
            rr=[r for r in ix[k] if r['type']=='fir' and (r['start'],r['end'])==m.span('fir')]
            if len(rr)==1 and val(rr[0]):
                fid=val(rr[0]);office=' '.join(m['office'].split());key='fir:'+fid+':'+office
                node(key,'FIR','fir',[edition,office,fid.split('/')[-1]],fid);fact(key,'registration_authority',office,mspan(k,m))
                fkeys.add(key);firm.append((key,k,mspan(k,m)))
        for z,p in P.items():
            text=p['text']
            for m in re.finditer(r'(?im)(?:\bPRAYER\s*:|^[ \t]*(?:This|These|The present)\s+(?:criminal\s+)?appeals?\b)',text):
                tail=text[m.end():m.end()+550]
                cut=re.search(r'\n[ \t]*\n[ \t]*\n|\n[ \t]*(?:For\s+Appellant|CORAM)\b',tail)
                hi=m.end()+(cut.start() if cut else len(tail)); clause=text[m.start():hi]
                if not re.search(r'\b(?:set\s+aside|challenge(?:s)?|appeal(?:s)?\s+arise(?:s)?\s+from|appeal(?:s)?\s+(?:is\s+)?(?:directed\s+)?against)\b',clause,re.I):continue
                rs=[r for r in ix[z] if r['type']=='case' and kind(r)=='trial' and m.start()<=r['start']<r['end']<=hi and val(r)]
                values={val(r) for r in rs}
                if len(values)!=1:continue
                if len(group)>1 and not re.search(r'\b(?:these\s+(?:criminal\s+)?appeals|appeals\s+(?:both|arise|challenge))\b',clause,re.I):continue
                tr=next(iter(values));key='trial:'+tr;trials.add(key)
                node(key,'Trial','case',[edition,bench+' trial recital','trial',tr.split('/')[-1]],tr)
                rw=w(z,m.start(),hi);fact(key,'identifier',tr,rw)
                for app,aw in group.items():
                    edge(key,'appealed_as',app,aw,rw);fact(app,'express_trial_target',tr,aw,rw)
                if z==k:
                    for fk,fkpg,fw in firm:
                        # Require the printed respondent block within the
                        # same proceeding header. Body FIR mentions stay naked.
                        if fkpg==k and proof[fw]['end']<=end:edge(fk,'proceeded_as',key,fw,rw)
        if len(group)==1:
            app=next(iter(group));av=d['nodes'][app]['value']
            for z,p in P.items():
                text=p['text']
                for m in re.finditer(r'(?im)^[ \t]*(?:\d{1,3}\s*\.[ \t]*)?(?:In\s+the\s+result|Accordingly|For\s+the\s+foregoing\s+reasons)[, \t]',text):
                    lead=text[:m.start()]
                    if lead.count('“')>lead.count('”') or lead.count('"')%2:continue
                    slab=text[m.start():m.start()+1300]
                    if re.search(r'\b(?:would\s+submit|if\s+(?:this|the)\s+appeal|quoted\s+above|quoted\s+below)\b',slab[:480],re.I):continue
                    mm=re.search(r'\b(?:the\s+)?appellants?\s+(?:is|are)\s+(?P<status>acquitted)\s+(?:of|from)\s+all(?:\s+the)?\s+charges\b',slab,re.I)
                    if not mm:mm=re.search(r'\bthis\s+(?:criminal\s+)?appeal\s+(?:is|stands)\s+(?P<status>dismissed|allowed)\b',slab,re.I)
                    if not mm:continue
                    # Either an exact repeated current docket in the same
                    # operative page or the exact explicitly linked trial in
                    # the operative text. Don't bind quoted/cited decisions.
                    rr=[r for r in ix[z] if r['type']=='case' and kind(r)=='appeal' and val(r)==av and r['start']<180]
                    tt=[r for r in ix[z] if r['type']=='case' and kind(r)=='trial' and ('trial:'+str(val(r))) in trials and m.start()<=r['start']<m.start()+1300]
                    if not rr and not tt:continue
                    ww=w(z,m.start(),m.start()+mm.end());b='final:'+app
                    node(b,'Final');edge(app,'merits_record',b,group[app],ww,w(z,*(lambda r:(r['start'],r['end']))((rr or tt)[0])))
                    fact(b,'disposition',mm['status'].lower(),ww)
    return d,proof
