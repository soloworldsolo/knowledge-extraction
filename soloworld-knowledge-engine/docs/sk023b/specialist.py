"""SK-023B research-only; no download, installation, or production import."""
import collections, hashlib, json, os, pathlib, shutil, stat, subprocess, sys, tempfile, time, zipfile
import supervisor_dummy as w
D=pathlib.Path(__file__).resolve().parent
WHEEL='en_legal_ner_sm-any-py3-none-any.whl'
SHA='6cb24d7a553a5468dc1df36440408074398da7067497beaa17fa55979925b2b6'
NBYTES=6529133
CAP=120.0
MAP={'JUDGE':('person','judge'),'LAWYER':('person','lawyer'),'OTHER_PERSON':('person',),
     'WITNESS':('person','witness'),'ORG':('organization',),'COURT':('organization',),
     'PETITIONER':('petitioner',),'RESPONDENT':('respondent',)}
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(n):return json.loads((D/n).read_text())
def write(n,v):
    with (D/n).open('x') as f:json.dump(v,f,ensure_ascii=False,indent=2)
def verify_seal():
    lines=(D/'SHA256SUMS').read_text().splitlines()
    expected={'a.pdf','b.pdf','c.pdf','panel.json','gold.json','freeze.py','specialist.py','supervisor_dummy.py'}
    files=set()
    for line in lines:
        h,n=line.split('  ',1)
        if n not in expected or n in files or digest(D/n)!=h: raise ValueError('sealed file drift')
        files.add(n)
    if files!=expected: raise ValueError('sealed file roster mismatch')
def spans(doc,text):
    out=[]
    for e in doc.ents:
        if not 0<=e.start_char<e.end_char<=len(text) or text[e.start_char:e.end_char]!=e.text:
            raise RuntimeError('model span failed the exact source check')
        out.append({'start':e.start_char,'end':e.end_char,'literal':e.text,'native_label':e.label_})
    return out
def worker():
    # The worker reads the panel only, never gold. No imports from the wheel.
    import spacy
    if spacy.__version__!='3.8.11' or sys.platform!='darwin' or os.uname().machine!='arm64':
        raise RuntimeError('runtime drift')
    spacy.require_cpu()
    artifact=D/WHEEL
    if artifact.stat().st_size!=NBYTES or digest(artifact)!=SHA: raise RuntimeError('wrong model bytes')
    with tempfile.TemporaryDirectory(prefix='model-extracted-',dir=D) as t:
        root=pathlib.Path(t)
        with zipfile.ZipFile(artifact) as z:
            members=[x for x in z.infolist() if x.filename.startswith('en_legal_ner_sm/en_legal_ner_sm-3.2.0/') and not x.is_dir()]
            if not members or len(members)>80 or sum(x.file_size for x in members)>48*1024*1024: raise RuntimeError('model archive bounds')
            seen=set()
            for x in members:
                p=pathlib.PurePosixPath(x.filename)
                if (p.is_absolute() or '\\' in x.filename or '..' in p.parts or p in seen
                        or stat.S_ISLNK(x.external_attr>>16)):
                    raise RuntimeError('unsafe archive member')
                seen.add(p)
                dst=root.joinpath(*p.parts)
                dst.parent.mkdir(parents=True,exist_ok=True)
                with z.open(x) as r,dst.open('xb') as f: shutil.copyfileobj(r,f)
        model=root/'en_legal_ner_sm/en_legal_ner_sm-3.2.0'
        meta=json.loads((model/'meta.json').read_text())
        if meta.get('version')!='3.2.0' or meta.get('spacy_version')!='>=3.2.2,<3.3.0' or meta.get('pipeline')!=['tok2vec','ner']:
            raise RuntimeError('archive metadata drift')
        # Approved only as a compatibility canary on a newer runtime. Warnings
        # are not hidden; any failure means no benchmark scope is processed.
        nlp=spacy.load(model)
        smoke='Justice Neha Sen heard Shri Nitin Rao, learned counsel for the Union of India.'
        check=spans(nlp(smoke),smoke)
        if not check or nlp.pipe_names!=['tok2vec','ner'] or not set(MAP)<=set(nlp.get_pipe('ner').labels):
            raise RuntimeError('compatibility smoke not established')
        write('smoke.json',{'spacy':spacy.__version__,'declared_spacy':meta['spacy_version'],'embedded_license':meta.get('license'),
                            'pipeline':nlp.pipe_names,'smoke_span_count':len(check)})
        panel=load('panel.json')
        if set(panel)!={'a128','b63','c1','c2'}:raise RuntimeError('panel drift')
        results={}
        for sid,scope in panel.items():
            t0=time.monotonic(); text=scope['text']; rows=spans(nlp(text),text)
            if len(rows)>200:raise RuntimeError('too many predictions')
            results[sid]={'elapsed_s':time.monotonic()-t0,'rows':rows}
        write('predictions.json',results)
        # Remain measurable until the supervisor sees a completed file and
        # explicitly acknowledges ordinary exit.
        (D/'worker-ready').touch(exist_ok=False)
        if sys.stdin.buffer.read(1)!=b'x':raise RuntimeError('supervisor vanished')
class Worker(w.PrivateDummy):
    def __init__(self):
        env=dict(os.environ)
        env.update({k:'1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS')})
        env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
        with (D/'worker.log').open('xb') as log:
            self.process=subprocess.Popen([sys.executable,'-IB','-c',
              'import sys;sys.path.insert(0,sys.argv[1]);import specialist;specialist.worker()',str(D)],
              env=env,start_new_session=True,stdout=log,stderr=log,stdin=subprocess.PIPE)
        self.pid=self.process.pid;self.owner=os.getpid();self.eligible=False
def supervised():
    os.umask(0o077);verify_seal()
    artifact=D/WHEEL
    if artifact.stat().st_size!=NBYTES or digest(artifact)!=SHA:raise RuntimeError('wrong model bytes')
    if any((D/n).exists() for n in ('worker.log','run-receipt.json','predictions.json','smoke.json','worker-ready')):raise RuntimeError('one attempt only')
    start=time.monotonic();end=start+CAP;limit=end-3
    peak=0;initial=None;last=None;d=None;cleanup=None;outcome='failed'
    try:
        initial=w.native_read(None,limit);peak=initial.rss_bytes
        if peak>=w.RSS_CEILING: raise w.TelemetryError('preflight memory limit')
        d=Worker();d.attest()
        while time.monotonic()<limit:
            s=w.native_read(d.pid,limit)
            peak=max(peak,s.rss_bytes)
            if peak>=w.RSS_CEILING or s.swapouts!=initial.swapouts:raise w.TelemetryError('resource limit or swapout')
            if (D/'worker-ready').is_file() and (D/'predictions.json').is_file():
                d.process.stdin.write(b'x');d.process.stdin.flush()
                if d.process.wait(timeout=min(1,max(0,limit-time.monotonic())))!=0:raise RuntimeError('worker failed')
                rows=w.process_rows(w.read_output(w.PS_FIELDS,min(limit,time.monotonic()+.45)))
                if any(p.pgid==d.pid for p in rows.values()):raise w.TelemetryError('worker group not gone')
                cleanup={'worker_reaped':True,'private_group_absent':True}
                d=None;outcome='finished';break
            time.sleep(w.POLL_S)
        else:raise TimeoutError('overall deadline')
    except BaseException as ex:outcome=f'{type(ex).__name__}: {ex}'
    finally:
        if d is not None:cleanup=d.cleanup(end)
        try: last=w.native_read(None,end)
        except Exception:pass
        ok=(outcome=='finished' and cleanup and last and initial and last.swapouts==initial.swapouts and time.monotonic()<=end)
        receipt={'eligible':bool(ok),'status':outcome,'elapsed_s':time.monotonic()-start,'peak_sampled_rss_bytes':peak,
                 'swapouts_start':initial.swapouts if initial else None,'swapouts_end':last.swapouts if last else None,
                 'cleanup':cleanup}
        write('run-receipt.json',receipt);print(json.dumps(receipt))
    return 0 if ok else 1
def ratio(a,b):return a/b if b else None
def score_panel(panel,gold,pred):
    if set(panel)!=set(gold) or set(panel)!=set(pred):raise ValueError('incomplete or foreign scopes')
    G=set();P=set();duplicates=0;outside=collections.Counter()
    for sid,s in panel.items():
        text=s['text']
        for row in gold[sid]:
            a,b,k=row['start'],row['end'],row['label']
            if not 0<=a<b<=len(text) or text[a:b]!=row['literal'] or (sid,a,b,k) in G:raise ValueError('invalid gold')
            G.add((sid,a,b,k))
        for row in pred[sid]['rows']:
            a,b,k=row['start'],row['end'],row['native_label']
            if not 0<=a<b<=len(text) or text[a:b]!=row['literal']:raise ValueError('invalid source span')
            if k not in MAP:outside[k]+=1
            for label in MAP.get(k,()):
                key=(sid,a,b,label)
                duplicates+=key in P;P.add(key)
    m={}
    for name,labels in [('literal',{'person','organization','designation'}),
                        ('participant',{'judge','lawyer','petitioner','respondent','witness','appellant'})]+[(k,{k}) for k in sorted({x[3] for x in G|P})]:
        g={x for x in G if x[3] in labels};p={x for x in P if x[3] in labels};hit=len(g&p)
        gs={x[:3] for x in g};ps={x[:3] for x in p}
        m[name]={'gold':len(g),'predicted':len(p),'exact_category_hits':hit,'precision':ratio(hit,len(p)),
                 'recall':ratio(hit,len(g)),'f1':ratio(2*hit,len(g)+len(p)),
                 'exact_span_matches':len(gs&ps),'exact_span_precision':ratio(len(gs&ps),len(ps)),
                 'exact_span_recall':ratio(len(gs&ps),len(gs)),
                 'exact_span_f1':ratio(2*len(gs&ps),len(gs)+len(ps)),
                 'category_accuracy_on_exact_predicted_spans':ratio(hit,sum(x[:3] in gs for x in p))}
    return {'metrics':m,'duplicate_observations':duplicates,'out_of_scope_native_labels':outside}
def self_test():
    panel=load('panel.json');gold=load('gold.json')
    x=score_panel(panel,gold,{k:{'rows':[]} for k in panel})
    assert x['metrics']['literal']['recall']==0 and x['metrics']['literal']['precision'] is None
    pp={'x':{'text':'A B'}};gg={'x':[{'start':0,'end':1,'literal':'A','label':'person'}]}
    ppred={'x':{'rows':[{'start':0,'end':1,'literal':'A','native_label':'ORG'},{'start':2,'end':3,'literal':'B','native_label':'ORG'}]}}
    assert score_panel(pp,gg,ppred)['metrics']['literal']['exact_span_matches']==1
    assert score_panel(pp,gg,ppred)['metrics']['literal']['category_accuracy_on_exact_predicted_spans']==0
    ppred['x']['rows'][0]['literal']='x'
    try:score_panel(pp,gg,ppred)
    except ValueError:pass
    else:raise AssertionError('ungrounded span admitted')
    print(json.dumps({'mock_only':True,'panel_scopes':len(panel),'gold_rows':sum(map(len,gold.values())),
                      'controls':['empty','wrong category','wrong source literal'],'model_requests':0}))
if __name__=='__main__':
    if sys.argv[1:]==['--self-test']:self_test()
    elif sys.argv[1:]==['--authorized-specialist-only']:raise SystemExit(supervised())
    elif sys.argv[1:]==['--score']:
        receipt=load('run-receipt.json')
        if not receipt.get('eligible'):raise SystemExit('Interrupted experiment is not eligible for scoring')
        predictions=load('predictions.json')
        print(json.dumps({'scores':score_panel(load('panel.json'),load('gold.json'),predictions),
                          'scope_seconds':{k:v['elapsed_s'] for k,v in predictions.items()},'resources':receipt},indent=2))
    else:raise SystemExit('Default disabled; use --self-test before authorization')
