"""SK-030 model-free-with-respect-to-LLMs, dependency research only."""
import json, re, sys, time
from pathlib import Path
import seed_title as titles
from extract29 import DATE
D=Path(__file__).resolve().parent
REPORT={'say','state','submit','allege','testify','contend','argue','aver','assert','deny','claim','report'}
MODAL={'shall','will','would','may','might','must','could','should'}
DIRECT={'direct','order','instruct'}
DECIDE={'allow','dismiss','acquit','dispose','set aside','withdraw'}
NP={'det','amod','compound','nummod','poss','possessive','flat','fixed','quantmod','case'}
TITLE_MOD={'amod','compound','nummod','flat','fixed'}
def norm(t):
    spans=list(re.finditer(r'\s+|[^\s]',t));return ''.join(' ' if x[0].isspace() else x[0] for x in spans),[(x.start(),x.end()) for x in spans]
def congrange(tokens):
    if not tokens:return None
    lo,hi=min(x.i for x in tokens),max(x.i for x in tokens)
    doc=next(iter(tokens)).doc
    if any(doc[i] not in tokens and not doc[i].is_punct for i in range(lo,hi+1)):return None
    return doc[lo].idx,doc[hi].idx+len(doc[hi])
def phrase(t,role=False):
    if t is None or t.pos_=='PRON' or t.lower_ in {'it','he','she','they','we','the same','which','who'}:return None
    path={t}
    def collect(k,budget):
        if budget<1:return
        for x in k.children:
            if x.dep_ in NP or x.dep_ in {'conj','cc'} and x.pos_ not in {'VERB','AUX'}:
                path.add(x);collect(x,budget-1)
    collect(t,4)
    if role:path={x for x in path if x.dep_!='det'}
    return congrange(path) if len(path)<=18 else None
def one(xs):
    xs=list(xs);return xs[0] if len(xs)==1 else None
def literal(m,span,text,offset=0):
    if not span:return None
    a,b=span
    lo,hi=m[a][0],m[b-1][1]
    return [lo+offset,hi+offset,text[lo:hi]]
def event(doc,mp,text,o,rows,quoted):
    out=[]
    for old in rows:
        lo,hi,raw=old['trigger']; assert text[lo-o:hi-o]==raw
        reached=[t for t in doc if t.idx<len(mp) and mp[t.idx][0]<hi-o and lo-o<mp[t.idx+len(t)-1][1]]
        v=one(x for x in reached if x.pos_=='VERB')
        q=dict(trigger=old['trigger'],actor=None,object=None,date=None,speaker=None,negation=None,status='unresolved',reporting_verb=None,proposition=None)
        if v is None:
            out.append(q);continue
        def children(x,deps):return [z for z in x.children if z.dep_ in deps]
        passive=bool(children(v,{'nsubjpass','auxpass'}))
        subject=one(children(v,{'nsubj','csubj','nsubjpass'}))
        objects=children(v,{'obj','dobj','attr','oprd'})
        # A same-voice, directly coordinated verb may share a syntactic subject.
        if subject is None and v.dep_=='conj' and not passive and not children(v.head,{'nsubjpass','auxpass'}):
            subject=one(children(v.head,{'nsubj'}))
        if passive:
            actor=one(x for a in children(v,{'agent'}) for x in children(a,{'pobj','obj'}))
            if actor is not None and actor.lemma_.casefold() in {'order','virtue','operation','reason','means'}:actor=None
            obj=subject
        else:
            actor=subject;obj=one(objects)
            if obj is None:
                obj=one(x for p in children(v,{'prep'}) if p.lower_ in {'into','with','of'} for x in children(p,{'pobj','obj'}))
        q['actor']=literal(mp,phrase(actor),text,o);q['object']=literal(mp,phrase(obj),text,o)
        negs=children(v,{'neg'})
        for aux in children(v,{'aux','auxpass'}):negs+=children(aux,{'neg'})
        q['negation']=bool(negs)
        date_hits=[]
        for p in children(v,{'prep','npadvmod'}):
            if p.dep_=='prep' and p.lower_!='on':continue
            a,b=p.left_edge.idx,p.right_edge.idx+len(p.right_edge)
            z=list(DATE.finditer(doc.text,a,b))
            if len(z)==1:date_hits.append(z[0].span())
        q['date']=literal(mp,one(date_hits),text,o)
        # Accept only ancestry through complement or coordination relations.
        top=v; reporter=None; proposition=None
        for _ in range(4):
            if top.head==top or top.dep_ not in {'ccomp','xcomp','conj'}:break
            if top.dep_ in {'ccomp','xcomp'} and top.head.lemma_.casefold() in REPORT:
                reporter=top.head;proposition=top;break
            top=top.head
        isquote=quoted or (text[:lo-o].count('“')>text[:lo-o].count('”'))
        lemma=v.lemma_.casefold()
        action='set aside' if ' '.join(raw.casefold().split())=='set aside' else lemma
        if reporter:
            sp=one(children(reporter,{'nsubj','nsubjpass'}))
            if children(reporter,{'nsubjpass','auxpass'}):
                sp=one(x for a in children(reporter,{'agent'}) for x in children(a,{'pobj','obj'}))
            q['speaker']=literal(mp,phrase(sp),text,o)
            q['reporting_verb']=literal(mp,(reporter.idx,reporter.idx+len(reporter)),text,o)
            span=congrange(set(proposition.subtree))
            if span and span[0]>reporter.idx:q['proposition']=literal(mp,span,text,o)
        elif lemma in REPORT:
            q['speaker']=literal(mp,phrase(actor),text,o)
        modal=any(x.lemma_.casefold() in MODAL for x in children(v,{'aux'}))
        if (reporter and reporter.lemma_.casefold() in {'allege','claim'}) or lemma=='allege' or any(x.lower_=='allegedly' for x in children(v,{'advmod'})):phase='alleged'
        elif modal:phase='proposed'
        elif lemma in DIRECT or v.dep_=='xcomp' and v.head.lemma_.casefold() in DIRECT:phase='directed'
        elif reporter or lemma in REPORT or lemma=='hold':phase='reported'
        elif action in DECIDE:
            # A verb alone does not distinguish a present ruling from a recital.
            known=any(x.lower_ in {'hereby','accordingly','consequently'} for x in children(v,{'advmod'}))
            phase='decided' if isquote or known else 'unresolved'
        elif v.tag_ in {'VBD','VBN'}:phase='recounted'
        else:phase='unresolved'
        if isquote and phase!='unresolved':phase='quoted_'+phase
        q['status']=phase
        out.append(q)
    return out

def title(doc,mp,text,o):
    revised={}
    for a,b in titles.predict(text):
        covered=[x for x in doc if a<=mp[x.idx][0]<b]
        heads=[x for x in covered if x.lower_ in titles.HEAD and x.pos_ in {'NOUN','PROPN'} and (x.head not in covered or x.head==x)]
        h=one(heads)
        if h is None:continue
        path={h}
        def follow(x,k):
            if not k:return
            for v in x.children:
                if v.dep_ in TITLE_MOD and v.lower_ in titles.MOD|titles.POST:
                    path.add(v);follow(v,k-1)
        follow(h,4)
        z=literal(mp,congrange(path),text,o)
        if z:revised[tuple(z[:2])]=z
    return list(revised.values())

def worker():
    import spacy
    import importlib.metadata as md
    spacy.require_cpu()
    assert md.version('en-core-web-sm')=='3.8.0'
    nlp=spacy.load('en_core_web_sm',exclude=['ner'])
    assert nlp.has_pipe('parser') and not nlp.has_pipe('ner')
    with (D/'worker-settings.json').open('x') as f:json.dump(dict(spacy=spacy.__version__,parser='en_core_web_sm 3.8.0',pipes=nlp.pipe_names),f)
    events=json.loads((D/'events-source.json').read_text())
    saved={x['id']:x for x in map(json.loads,(D/'saved-triggers.jsonl').read_text().splitlines())}
    other=json.loads((D/'title-source.json').read_text())
    with (D/'dep-results.jsonl').open('x') as f:
        for typ,inputs in [('event',events),('title',other)]:
            for s in inputs:
                t=s.get('text',s.get('native_text')); start=time.perf_counter()
                o=s.get('offset',s.get('scope_start'))
                k=s['id'];raw,mp=norm(t)
                try:
                    doc=nlp(raw)
                    rows=event(doc,mp,t,o,saved[k]['rows'],s['quoted']) if typ=='event' else title(doc,mp,t,o)
                    error=None
                except (IndexError,ValueError,TypeError) as e:rows=[];error=type(e).__name__
                f.write(json.dumps(dict(id=k,kind=typ,rows=rows,error=error,ms=1000*(time.perf_counter()-start),key=[s['pdf_sha256'],s['physical_page'],s.get('page_sha256',s.get('native_page_sha256'))]),ensure_ascii=False)+'\n')
                f.flush()
    (D/'ready').touch(exist_ok=False)
    if sys.stdin.buffer.read(1)!=b'x':raise RuntimeError('supervisor exited')
